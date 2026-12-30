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
const CORE_STATUS: &str = "/core/v1/status";
pub const DOWNLOADS: &str = "/core/v1/downloads";
pub fn remote() -> bool {
    std::env::var("RF_REMOTE").as_deref() == Ok("1")
}
pub fn staged() -> bool {
    std::env::var("RF_CORE_STAGE").as_deref() == Ok("1")
}
pub fn home() -> PathBuf {
    PathBuf::from(std::env::var_os("HOME").unwrap())
}
pub fn launcher() -> PathBuf {
    home().join(".local/share/rf-launcher")
}
pub enum Event {
    ChatSocket(TcpStream),
    Downloads(std::result::Result<Value, String>),
    State(Value, Board, bool),
    Offline,
    RelayError(String),
    PanelError(String),
    Chunk(String, bool),
    Done(std::result::Result<String, String>),
}
#[cfg(test)]
thread_local! {
    static FIXTURE_PORT: std::cell::Cell<Option<u16>> = const { std::cell::Cell::new(None) };
}
fn connection() -> Result<(u16, String)> {
    if remote() {
        let port = std::env::var("RF_REMOTE_PORT")
            .ok()
            .and_then(|s| s.parse::<u16>().ok())
            .filter(|p| *p != 0)
            .ok_or("Invalid RF_REMOTE_PORT. Reopen LAN Access.")?;
        let key = fs::read_to_string(home().join(".local/share/rf-core/remote/key"))
            .map_err(|_| "Cannot read relay key. Reopen LAN Access.")?;
        if key.trim().is_empty() || key.trim().contains(['\r', '\n']) {
            return Err("Invalid relay key. Reopen LAN Access.".into());
        }
        return Ok((port, key));
    }
    #[cfg(test)]
    if let (Ok(port), Ok(path)) = (
        std::env::var("RF_TEST_PORT"),
        std::env::var("RF_TEST_KEY_FILE"),
    ) {
        return Ok((port.parse()?, fs::read_to_string(path)?));
    }
    #[cfg(test)]
    if let Some(port) = FIXTURE_PORT.get() {
        return Ok((port, "offline-fixture".into()));
    }
    let (dir, port) = if staged() {
        (home().join(".local/share/rf-core/service"), 11440)
    } else {
        (launcher(), 11438)
    };
    Ok((port, fs::read_to_string(dir.join("key"))?))
}
pub fn call(path: &str, body: Value, stream: impl FnMut(String, bool)) -> Result<Value> {
    call_watched(path, body, stream, |_| {})
}
pub fn call_watched(
    path: &str,
    body: Value,
    mut stream: impl FnMut(String, bool),
    watch: impl FnOnce(TcpStream),
) -> Result<Value> {
    if remote()
        && !matches!(
            (path, body.is_null()),
            ("/monitor", true) | ("/load" | "/v1/chat/completions", false)
        )
    {
        return Err("Unavailable over LAN Access".into());
    }
    let (port, key) = connection()?;
    let mut socket = TcpStream::connect_timeout(
        &format!("127.0.0.1:{port}").parse()?,
        Duration::from_secs(2),
    )?;
    socket.set_read_timeout(Some(Duration::from_secs(
        if body.is_null() || path == DOWNLOADS {
            3
        } else {
            590
        },
    )))?;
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
    write!(socket,"{method} {path} HTTP/1.0\r\nHost: 127.0.0.1:{port}\r\nAuthorization: Bearer {}\r\n{active}Content-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{data}",key.trim(),data.len())?;
    watch(socket.try_clone()?);
    let mut reader = BufReader::new(socket);
    let mut header = String::new();
    reader.read_line(&mut header)?;
    let code = header.split_whitespace().nth(1);
    if path == CORE_STATUS && matches!(code, Some("404" | "405")) {
        return Ok(Value::Null);
    }
    let ok = code == Some("200");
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
    let mut obj: Value = match serde_json::from_str(&raw) {
        Err(_) if remote() => {
            return Err("Invalid LAN server response. Check the connection.".into())
        }
        result => result?,
    };
    if path == CORE_STATUS && ok && !valid_status(&obj) {
        return Err("Invalid Core status".into());
    }
    if !ok {
        if remote() {
            return Err(relay_error(&obj).into());
        }
        return Err(display_label(
            obj["error"]["message"]
                .as_str()
                .unwrap_or("Request rejected by model service"),
        )
        .into());
    }
    if matches!(path, CORE_STATUS | DOWNLOADS | "/monitor" | "/v1/models") {
        display_metadata(&mut obj);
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

// Apply aliases only to display metadata. IDs, URLs and chat text stay verbatim.
pub fn display_label(label: &str) -> String {
    let mut text = label.to_owned();
    let mut lower = label.to_ascii_lowercase();
    for (alias, name) in [
        ("caldera / basalt", "RF HIP STQ"),
        ("tempest", "RF HIP Coding"),
        ("caldera stq", "RF HIP STQ"),
        ("caldera", "RF HIP STQ"),
        ("basalt", "RF HIP STQ"),
        ("saloqt / rdna4-amd-infer", "RF HIP DSpark"),
        ("saloqt", "RF HIP DSpark"),
        ("rdna4-amd-infer", "RF HIP DSpark"),
        ("rdna boosts / llama.cpp", "RF HIP Accelerated"),
        ("rdna boosts", "RF HIP Accelerated"),
        ("llama.cpp", "RF HIP Standard"),
        ("llama-server", "RF HIP Standard"),
        ("polystrata", "RF HIP Unified"),
        ("strata ncx", "RF HIP Streaming"),
        ("strata", "RF HIP Hybrid"),
        ("exllamav3 / tabbyapi", "RF HIP Vector"),
        ("exllamav3", "RF HIP Vector"),
        ("rf hip exl3", "RF HIP Vector"),
        ("exl3", "RF HIP Vector"),
        ("tabbyapi", "RF Serving"),
        ("valinor", "RF HIP Adaptive"),
        ("octaquanta", "RF HIP Lattice"),
        ("mofumofu", "RF HIP MoE"),
        ("kvmem", "RF Memory"),
    ] {
        while let Some(start) = lower.find(alias) {
            text.replace_range(start..start + alias.len(), name);
            lower.replace_range(start..start + alias.len(), name);
        }
    }
    text
}

fn display_metadata(obj: &mut Value) {
    let Some(fields) = obj.as_object_mut() else {
        return;
    };
    for (key, value) in fields {
        match (key.as_str(), value) {
            (
                "name" | "engine" | "format" | "message" | "error" | "route" | "reason" | "policy"
                | "state",
                Value::String(s),
            ) => *s = display_label(s),
            ("events", Value::Array(events)) => {
                for event in events {
                    if let Value::String(s) = event {
                        *s = display_label(s);
                    }
                }
            }
            ("current", current) => display_metadata(current),
            ("data" | "models" | "engines" | "rows", Value::Array(items)) => {
                items.iter_mut().for_each(display_metadata);
            }
            _ => {}
        }
    }
}
fn relay_error(obj: &Value) -> String {
    obj["error"]["message"]
        .as_str()
        .or_else(|| obj["error"].as_str())
        .or_else(|| obj["message"].as_str())
        .filter(|s| !s.trim().is_empty())
        .unwrap_or("LAN server rejected the request. Check LAN Access permissions.")
        .chars()
        .take(300)
        .collect()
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
        if !obj["error"].is_null() {
            if remote() {
                return Err(relay_error(&obj).into());
            }
            return Err(
                "RF Core could not complete generation. Check local service diagnostics.".into(),
            );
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
fn valid_status(s: &Value) -> bool {
    s["version"] == 1
        && s.get("active")
            .is_some_and(|v| v.is_null() || v.is_string())
        && s["window"].is_u64()
        && ["route", "policy", "reason"]
            .iter()
            .all(|&k| s[k].is_string())
}

fn snapshot() -> Result<Value> {
    let mut monitor = query("/monitor", Value::Null)?;
    if !monitor.is_object() {
        return Err("Invalid monitor response".into());
    }
    let core = query(CORE_STATUS, Value::Null).unwrap_or_default();
    monitor["core"] = if core["active"] == monitor["active"] {
        core
    } else {
        Value::Null
    };
    Ok(monitor)
}

fn relay_snapshot() -> Result<Value> {
    let d = query("/monitor", Value::Null)?;
    if !d
        .get("active")
        .is_some_and(|v| v.is_null() || v.is_string())
    {
        return Err("LAN server returned invalid model status".into());
    }
    Ok(d)
}

pub fn remote_load(id: &str, window: u32) -> Result<String> {
    if !remote() || relay_snapshot()?["remote_switch"] != true {
        return Err("Model switching is disabled on this LAN server.".into());
    }
    query("/load", json!({"model":id,"window":window}))?;
    Ok(format!("Load requested for {id}"))
}

pub fn observe(tx: Sender<Event>) {
    if remote() {
        std::thread::spawn(move || loop {
            let event = match relay_snapshot() {
                Ok(d) => Event::State(d, Board::default(), false),
                Err(e) => Event::RelayError(e.to_string()),
            };
            if tx.send(event).is_err() {
                break;
            }
            std::thread::sleep(Duration::from_secs(1));
        });
        return;
    }
    std::thread::spawn(move || loop {
        let lan = !staged()
            && Command::new("systemctl")
                .args(["--user", "is-active", "--quiet", "rf-laptop"])
                .status()
                .is_ok_and(|s| s.success());
        let e = match (snapshot(), Board::read()) {
            (Ok(d), Ok(b)) => Event::State(d, b, lan),
            _ => Event::Offline,
        };
        if tx.send(e).is_err() {
            break;
        }
        std::thread::sleep(Duration::from_secs(1));
    });
}
fn load_request(id: &str, window: u32, state: &Value, guarded: bool) -> Result<Value> {
    if state.get("active") != Some(&Value::Null) {
        return Err("Unload the active model before switching model or context.".into());
    }
    let mut body = json!({"model":id,"window":window});
    if guarded {
        body["idle_only"] = json!(true);
    }
    Ok(body)
}

pub fn load(id: &str, window: u32) -> Result<String> {
    load_profile(id, window, false)
}
pub fn load_profile(id: &str, window: u32, standard: bool) -> Result<String> {
    let core = query(CORE_STATUS, Value::Null)?;
    let guarded = !core.is_null();
    let state = if guarded {
        core
    } else {
        query("/monitor", Value::Null)?
    };
    let mut body = load_request(id, window, &state, guarded)?;
    if standard {
        if !guarded || window != 32 || !matches!(id, "qwen4-35b" | "muse-glimmer-30b") {
            return Err("Standard override requires a supported 32K model".into());
        }
        body["standard"] = json!(true);
    }
    query("/load", body)?;
    if staged() {
        return Ok(format!("Ready · {window}K context"));
    }
    #[cfg(test)]
    if FIXTURE_PORT.get().is_some() {
        return Ok(format!("Ready · {window}K context"));
    }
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
    fn offline_client_lifecycle() -> Result<()> {
        use std::process::{Child, Stdio};
        struct Fixture(Child);
        impl Drop for Fixture {
            fn drop(&mut self) {
                FIXTURE_PORT.set(None);
                drop(self.0.stdin.take());
                let _ = self.0.wait();
            }
        }
        let mut fixture = Fixture(
            Command::new("node")
                .env_clear()
                .env("PATH", std::env::var_os("PATH").unwrap())
                .arg(concat!(
                    env!("CARGO_MANIFEST_DIR"),
                    "/../design-lab/fake-core.cjs"
                ))
                .stdin(Stdio::piped())
                .stdout(Stdio::piped())
                .spawn()?,
        );
        let mut port = String::new();
        BufReader::new(fixture.0.stdout.take().unwrap()).read_line(&mut port)?;
        FIXTURE_PORT.set(Some(port.trim().parse()?));
        let catalog = query(DOWNLOADS, Value::Null)?;
        let id = catalog["models"][0]["id"].as_str().unwrap();
        assert_eq!(id, "qwen4-35b");
        assert_eq!(catalog["engines"][0]["name"], "RF HIP Vector");
        assert_eq!(query("/v1/models", Value::Null)?["data"][0]["id"], id);
        assert_eq!(snapshot()?["core"]["route"], "idle");
        load(id, 32)?;
        let state = snapshot()?;
        assert_eq!(state["active"], id);
        assert_eq!(state["core"]["window"], 32);
        assert_eq!(state["core"]["route"], "RF HIP STQ");
        assert_eq!(state["core"]["reason"], "RF HIP Standard unavailable");
        assert_eq!(state["events"][0], "RF HIP Hybrid idle");
        assert!(load(id, 64).unwrap_err().to_string().contains("Unload"));
        let mut chunks = vec![];
        let usage = call(
            "/v1/chat/completions",
            json!({"model":id,"stream":true,
            "messages":[{"role":"user","content":"Hello π"}],"max_tokens":128,"temperature":0}),
            |text, thought| chunks.push((text, thought)),
        )?;
        assert_eq!(
            chunks,
            [
                ("thinking".into(), true),
                ("π".into(), false),
                ("!".into(), false)
            ]
        );
        assert_eq!(usage["completion_tokens"], 2);
        query("/stop", json!({}))?;
        assert_eq!(snapshot()?["core"]["route"], "idle");
        Ok(())
    }
    #[test]
    fn core_and_legacy_loads() {
        let mut s = json!({"version":1,"active":null,"route":"idle","policy":"auto","reason":"","window":0});
        assert!(valid_status(&s));
        assert_eq!(load_request("m", 32, &s, true).unwrap()["idle_only"], true);
        assert_eq!(
            load_request("m", 32, &s, false).unwrap(),
            json!({"model":"m","window":32})
        );
        s["active"] = json!("other");
        assert!(load_request("m", 32, &s, true).is_err());
        assert!(load_request("m", 32, &s, false).is_err());
        s["window"] = json!("32K");
        assert!(!valid_status(&s));
        assert!(!valid_status(&json!({})));
    }
    #[test]
    #[ignore = "loads the local Qwen4 model; requires an idle workstation"]
    fn workstation() -> Result<()> {
        let status = query("/monitor", Value::Null)?;
        assert!(status["active"].is_null());
        assert_eq!(status["contexts"].as_object().unwrap().len(), 7);
        let id = "qwen4-35b";
        if !staged()
            || std::env::var_os("RF_TEST_PORT").is_none()
            || std::env::var_os("RF_TEST_KEY_FILE").is_none()
        {
            return Err("This test requires the isolated development service".into());
        }
        query("/load", json!({"model":id,"window":32,"idle_only":true}))?;
        let route = query(CORE_STATUS, Value::Null)?;
        let mut answer = String::new();
        let response = call(
            "/v1/chat/completions",
            json!({"model":id,"messages":[{"role":"user","content":"Reply only with the number: 14 times 8."}],"temperature":0.2,"rf_default_temperature":true,"max_tokens":256,"stream":true}),
            |t, thought| {
                if !thought {
                    answer += &t
                }
            },
        );
        query("/stop", json!({}))?;
        response?;
        assert_eq!(route["route"], "RF HIP Direct");
        assert_eq!(answer.trim().trim_end_matches('.'), "112");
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
