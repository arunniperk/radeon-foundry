use std::{fs, path::Path};

const MIB: u64 = 1024 * 1024;

#[derive(Debug, Clone, Copy)]
pub struct Board {
    pub used_mib: u64,
    pub total_mib: u64,
    pub hot_c: f64,
    pub available_ram_mib: u64,
}

fn read(path: &Path) -> Result<String, String> {
    fs::read_to_string(path).map_err(|e| format!("{}: {e}", path.display()))
}

fn positive(text: &str, name: &str) -> Result<u64, String> {
    if text.bytes().all(|b| b.is_ascii_digit()) {
        if let Ok(n) = text.parse::<u64>() {
            if n > 0 {
                return Ok(n);
            }
        }
    }
    Err(format!("Invalid {name} reading"))
}

fn number(dir: &Path, name: &str) -> Result<u64, String> {
    positive(read(&dir.join(name))?.trim(), name)
}

fn available_ram(info: &str) -> Result<u64, String> {
    let mut rows = info.lines().filter_map(|s| s.strip_prefix("MemAvailable:"));
    let mut fields = rows
        .next()
        .ok_or("Missing MemAvailable")?
        .split_whitespace();
    let kb = positive(fields.next().unwrap_or_default(), "MemAvailable")?;
    if fields.next() != Some("kB") || fields.next().is_some() || rows.next().is_some() {
        return Err("Invalid MemAvailable record".into());
    }
    Ok(kb / 1024)
}

fn hottest(gpu: &Path) -> Result<f64, String> {
    let dirs = fs::read_dir(gpu.join("hwmon")).map_err(|e| format!("GPU hwmon: {e}"))?;
    for entry in dirs {
        let hw = entry.map_err(|e| format!("GPU hwmon: {e}"))?.path();
        if read(&hw.join("name"))?.trim() != "amdgpu" {
            continue;
        }
        let mut hot = 0;
        for (index, label) in [(1, "edge"), (2, "junction"), (3, "mem")] {
            if read(&hw.join(format!("temp{index}_label")))?.trim() != label {
                return Err(format!("Expected GPU temp{index} sensor: {label}"));
            }
            hot = hot.max(number(&hw, &format!("temp{index}_input"))?);
        }
        return Ok(hot as f64 / 1000.0);
    }
    Err("Missing amdgpu hwmon at 0000:0d:00.0".into())
}

fn validate(board: &Board) -> Result<(), String> {
    if board.used_mib == 0 || board.used_mib > board.total_mib {
        return Err("Invalid VRAM usage or capacity".into());
    }
    if !board.hot_c.is_finite() || board.hot_c <= 0.0 {
        return Err("Invalid GPU temperature".into());
    }
    if board.available_ram_mib == 0 {
        return Err("No available host RAM".into());
    }
    Ok(())
}

/// Read one sample without applying cold-launch limits.
pub fn inspect() -> Result<Board, String> {
    let gpu = Path::new("/sys/bus/pci/devices/0000:0d:00.0");
    if read(&gpu.join("vendor"))?.trim() != "0x1002"
        || read(&gpu.join("device"))?.trim() != "0x7550"
    {
        return Err("Expected AMD 1002:7550 at 0000:0d:00.0".into());
    }
    let used = number(gpu, "mem_info_vram_used")?;
    let board = Board {
        // Round conservatively so partial MiB cannot hide a limit violation.
        used_mib: 1 + (used - 1) / MIB,
        total_mib: number(gpu, "mem_info_vram_total")? / MIB,
        hot_c: hottest(gpu)?,
        available_ram_mib: available_ram(&read(Path::new("/proc/meminfo"))?)?,
    };
    validate(&board)?;
    Ok(board)
}

/// Check a cold-launch snapshot. Continued peak monitoring requires fresh samples.
pub fn admit(board: &Board) -> Result<(), String> {
    validate(board)?;
    if board.used_mib > 15_850 {
        return Err("VRAM usage exceeds 15850 MiB".into());
    }
    if board.hot_c >= 100.0 {
        return Err("GPU temperature reached 100 C".into());
    }
    if board.available_ram_mib < 2048 {
        return Err("Available host RAM below 2048 MiB".into());
    }
    if board.total_mib - board.used_mib < 1536 {
        return Err("Cold launch requires 1536 MiB free VRAM".into());
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    const OK: Board = Board {
        used_mib: 14_848,
        total_mib: 16_384,
        hot_c: 99.999,
        available_ram_mib: 2048,
    };

    #[test]
    fn cold_launch_boundaries() {
        assert!(admit(&OK).is_ok());
        let mut b = OK;
        b.used_mib += 1;
        assert!(admit(&b).is_err());
        b = OK;
        b.available_ram_mib -= 1;
        assert!(admit(&b).is_err());
    }

    #[test]
    fn peak_is_independent_of_capacity() {
        let mut b = OK;
        b.total_mib = 32_768;
        b.used_mib = 15_850;
        assert!(admit(&b).is_ok());
        b.used_mib += 1;
        assert!(admit(&b).is_err());
    }

    #[test]
    fn invalid_or_hot_samples_fail_closed() {
        let mut b = OK;
        for temp in [100.0, 101.0, 0.0, -1.0, f64::NAN, f64::INFINITY] {
            b.hot_c = temp;
            assert!(admit(&b).is_err());
        }
        b = OK;
        for used in [0, b.total_mib + 1, u64::MAX] {
            b.used_mib = used;
            assert!(admit(&b).is_err());
        }
    }

    #[test]
    fn strict_ram_units_and_single_record() {
        assert_eq!(available_ram("MemAvailable: 2097151 kB\n"), Ok(2047));
        for text in [
            "",
            "MemAvailable: 0 kB",
            "MemAvailable: -1 kB",
            "MemAvailable: 4000000 MB",
            "MemAvailable: 4000000 kB\nMemAvailable: 1 kB",
        ] {
            assert!(available_ram(text).is_err());
        }
    }
}
