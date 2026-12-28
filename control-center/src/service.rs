use serde_json::{json, Value};
use std::{
    fs,
    io::{BufRead, BufReader, Read, Write},
    net::TcpStream,
    path::PathBuf,
    process::Command,
    sync::mpsc::Sender,
    time::Duration,
};
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error>>;
pub fn home() -> PathBuf {
    PathBuf::from(std::env::var_os("HOME").unwrap())
}
pub fn launcher() -> PathBuf {
    home().join(".local/share/rf-launcher")
}
pub enum Event {
    State(Value, Board, bool),
    Offline,
    Chunk(String, bool),
    Done(std::result::Result<String, String>),
}
pub fn call(path: &str, body: Value, mut stream: impl FnMut(String, bool)) -> Result<Value> {
    let key = fs::read_to_string(launcher().join("key"))?;
    let mut socket =
        TcpStream::connect_timeout(&"127.0.0.1:11438".parse()?, Duration::from_secs(2))?;
    socket.set_read_timeout(Some(Duration::from_secs(if body.is_null() {
        3
    } else {
        590
    })))?;
    let (method, data) = if body.is_null() {
        ("GET", String::new())
    } else {
        ("POST", body.to_string())
    };
    let active = if path == "/v1/chat/completions" {
        "X-Foundry-Active-Only: 1\r\n"
    } else {
        ""
    };
    write!(socket,"{method} {path} HTTP/1.0\r\nHost: 127.0.0.1:11438\r\nAuthorization: Bearer {}\r\n{active}Content-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{data}",key.trim(),data.len())?;
    let mut reader = BufReader::new(socket);
    let mut header = String::new();
    reader.read_line(&mut header)?;
    let ok = header.split_whitespace().nth(1) == Some("200");
    let mut events = false;
    loop {
        header.clear();
        if reader.read_line(&mut header)? == 0 {
            return Err("Service disconnected".into());
        }
        if header.trim().is_empty() {
            break;
        }
        events |= header.contains("text/event-stream");
    }
    if ok && events {
        return parse_stream(reader, stream);
    }
    let mut raw = String::new();
    reader.take(16 << 20).read_to_string(&mut raw)?;
    let obj: Value = serde_json::from_str(&raw)?;
    if !ok {
        return Err(obj["error"]["message"]
            .as_str()
            .unwrap_or("Request rejected by model service")
            .to_owned()
            .into());
    }
    if body["stream"] == true {
        stream(
            obj["choices"][0]["message"]["content"]
                .as_str()
                .ok_or("Empty response")?
                .to_owned(),
            false,
        )
    }
    Ok(obj)
}
fn parse_stream(reader: impl BufRead, mut emit: impl FnMut(String, bool)) -> Result<Value> {
    let mut ended = false;
    let mut usage = Value::Null;
    for line in reader.lines() {
        let line = line?;
        let Some(data) = line.strip_prefix("data:") else {
            continue;
        };
        let data = data.trim();
        if data == "[DONE]" {
            ended = true;
            break;
        }
        if data.is_empty() {
            continue;
        }
        let obj: Value = serde_json::from_str(data)?;
        if let Some(e) = obj["error"]["message"].as_str() {
            return Err(e.to_owned().into());
        }
        if !obj["usage"].is_null() {
            usage = obj["usage"].clone()
        }
        let c = &obj["choices"][0];
        ended |= c["finish_reason"].is_string();
        let d = &c["delta"];
        for field in ["reasoning_content", "reasoning", "content"] {
            if let Some(s) = d[field].as_str() {
                emit(s.to_owned(), field != "content")
            }
        }
    }
    if !ended {
        return Err("Incomplete stream".into());
    }
    Ok(usage)
}
pub fn query(path: &str, body: Value) -> Result<Value> {
    call(path, body, |_, _| {})
}
pub fn rate(row: &Value) -> String {
    for (name, unit) in [
        ("rate", "tok/s"),
        ("avg", "tok/s estimated"),
        ("wall", "tok/s overall"),
        ("chunks_s", "chunks/s"),
    ] {
        if let Some(x) = row[name].as_f64() {
            return format!("{x:.1} {unit}");
        }
    }
    "—".into()
}
#[derive(Default)]
pub struct Board {
    pub used: f32,
    pub gtt: f32,
    pub total: f32,
    pub ram: f32,
    pub available: f32,
    pub load: f32,
    pub watts: f32,
    pub temps: [f32; 3],
    pub fan: f32,
}
impl Board {
    pub fn read() -> Result<Self> {
        let gpu = PathBuf::from("/sys/bus/pci/devices/0000:0d:00.0");
        let hw = fs::read_dir(gpu.join("hwmon"))?
            .next()
            .ok_or("Missing sensors")??
            .path();
        let read = |p: PathBuf| {
            fs::read_to_string(p)
                .ok()
                .and_then(|s| s.trim().parse::<f32>().ok())
                .unwrap_or(f32::NAN)
        };
        let mem = fs::read_to_string("/proc/meminfo")?;
        let gib = |name: &str| {
            mem.lines()
                .find(|l| l.starts_with(name))
                .and_then(|l| l.split_whitespace().nth(1)?.parse::<f32>().ok())
                .unwrap_or(0.)
                / 1048576.
        };
        Ok(Self {
            used: read(gpu.join("mem_info_vram_used")) / 1073741824.,
            gtt: read(gpu.join("mem_info_gtt_used")) / 1073741824.,
            total: read(gpu.join("mem_info_vram_total")) / 1073741824.,
            ram: gib("MemTotal:"),
            available: gib("MemAvailable:"),
            load: read(gpu.join("gpu_busy_percent")),
            watts: read(hw.join("power1_average")) / 1e6,
            temps: [1, 2, 3].map(|i| read(hw.join(format!("temp{i}_input"))) / 1000.),
            fan: read(hw.join("fan1_input")),
        })
    }
}
pub fn observe(tx: Sender<Event>) {
    std::thread::spawn(move || loop {
        let lan = Command::new("systemctl")
            .args(["--user", "is-active", "--quiet", "rf-laptop"])
            .status()
            .is_ok_and(|s| s.success());
        let e = match (query("/monitor", Value::Null), Board::read()) {
            (Ok(d), Ok(b)) => Event::State(d, b, lan),
            _ => Event::Offline,
        };
        if tx.send(e).is_err() {
            break;
        }
        std::thread::sleep(Duration::from_secs(1));
    });
}
pub fn load(id: &str, window: u32) -> Result<String> {
    query("/load", json!({"model":id,"window":window}))?;
    let sync = Command::new("/usr/bin/python3")
        .arg("-B")
        .arg(launcher().join("sync-context.py"))
        .status();
    Ok(if sync.is_ok_and(|s| s.success()) {
        format!("Ready · {window}K context")
    } else {
        "Model loaded. OpenCode context sync failed.".into()
    })
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    #[ignore = "loads the local Qwen4 model; requires an idle workstation"]
    fn workstation() -> Result<()> {
        let status = query("/monitor", Value::Null)?;
        assert!(status["active"].is_null());
        assert_eq!(status["contexts"].as_object().unwrap().len(), 7);
        let id = "qwen4-35b";
        query("/load", json!({"model":id}))?;
        let mut answer = String::new();
        let response = call(
            "/v1/chat/completions",
            json!({"model":id,"messages":[{"role":"user","content":"Reply only with the number: 14 times 8."}],"temperature":0,"max_tokens":256,"stream":true}),
            |t, thought| {
                if !thought {
                    answer += &t
                }
            },
        );
        query("/stop", json!({}))?;
        response?;
        assert!(answer.contains("112"));
        assert!(query("/monitor", Value::Null)?["active"].is_null());
        Ok(())
    }
    #[test]
    fn stream() {
        let mut s = vec![];
        parse_stream(
            &b"data: {\"choices\":[{\"delta\":{\"content\":\"hello\"}}]}\n\ndata: [DONE]\n"[..],
            |t, r| s.push((t, r)),
        )
        .unwrap();
        assert_eq!(s, [("hello".into(), false)]);
    }
    #[test]
    fn interrupted() {
        assert!(parse_stream(&b"data: {}\n"[..], |_, _| {}).is_err())
    }
    #[test]
    fn estimated() {
        assert!(rate(&json!({"avg":54})).contains("estimated"));
    }
}
