mod contracts;
mod hardware;
#[allow(dead_code)]
#[path = "../../control-center/src/service.rs"]
mod service;
use serde_json::{json, Value};
use service::Result;
use std::{
    env,
    io::{self, Read, Write},
    path::{Path, PathBuf},
};

const ENGINES: &str = include_str!("../engines.json");
const MODELS: &str = include_str!("../models.json");
fn engines() -> Value {
    serde_json::from_str(ENGINES).expect("validated engine manifest")
}
fn models() -> Value {
    serde_json::from_str(MODELS).expect("validated model manifest")
}
const CREDITS: &str = include_str!("../../THIRD_PARTY_NOTICES.md");
fn inventory() -> Value {
    let mut out = json!({});
    for v in engines().as_object().unwrap().values() {
        let id = v["id"].as_str().unwrap();
        out[id] = json!({"name":v["label"],"source_present":artifact(&root(),v["source"].as_str().unwrap()).is_dir(),"files_present":files(&root(),&v["artifacts"])});
    }
    out
}
fn artifact(root: &Path, relative: &str) -> PathBuf {
    if let Some(suffix) = relative.strip_prefix("build/rf-release-test/") {
        let runtime = root.join("build/rf-core-runtime");
        if runtime.join("run.sh").is_file() {
            if suffix.starts_with("src/Strata-") {
                let tail = suffix
                    .split_once('/')
                    .unwrap()
                    .1
                    .split_once('/')
                    .map_or("", |(_, tail)| tail);
                return runtime.join("src/strata-current").join(tail);
            }
            return runtime.join(suffix);
        }
    }
    root.join(relative)
}
fn files(root: &Path, items: &Value) -> bool {
    items.as_array().is_some_and(|paths| {
        !paths.is_empty()
            && paths.iter().all(|v| {
                v.as_str().is_some_and(|p| {
                    artifact(root, p)
                        .metadata()
                        .is_ok_and(|m| m.is_file() && m.len() > 0)
                })
            })
    })
}
fn root() -> PathBuf {
    env::var_os("RF_ROOT")
        .map(PathBuf::from)
        .unwrap_or_else(|| service::home().join("RadeonFoundry"))
}
fn plan(id: &str, caps: &Value) -> Result<Value> {
    let catalog = models();
    let m = catalog.get(id).ok_or("Unknown model; run rf-core list")?;
    let engines = engines();
    let backend = m["backend"].as_str().ok_or("Missing engine ID")?;
    let mut needs = vec![backend];
    if let Some(extra) = m["needs"].as_array() {
        for v in extra {
            needs.push(v.as_str().ok_or("Invalid dependency")?);
        }
    }
    let present = needs
        .iter()
        .all(|&key| files(&root(), &engines[key]["artifacts"]));
    let weights = files(&root().with_file_name("Models"), &m["weights"]);
    let deps: Vec<_> = needs.iter().map(|k| &engines[*k]["id"]).collect();
    Ok(
        json!({"id":id,"capabilities":caps["routes"][id],"engine":engines[backend]["id"],"engine_name":engines[backend]["label"],"dependencies":deps,"format":m["format"],"reason":m["reason"],"engine_files":present,"target_files":weights,"files_present":present&&weights}),
    )
}
fn get(path: &str) -> Result<Value> {
    service::query(path, Value::Null)
}
fn core_status() -> Result<Option<Value>> {
    // Shared transport maps only 404/405 to null and checks the v1 schema.
    let status = get("/core/v1/status")?;
    if status.is_null() {
        return Ok(None);
    }
    check_snapshot(&status)?;
    Ok(Some(status))
}
fn check_snapshot(status: &Value) -> Result<()> {
    let window = status["window"].as_u64().ok_or("Invalid core window")?;
    match status.get("active") {
        Some(Value::Null) if window == 0 && status["route"] == "idle" => Ok(()),
        Some(Value::String(id))
            if !id.trim().is_empty()
                && contracts::WINDOWS.contains(&window)
                && status["route"] != "idle"
                && status["route"]
                    .as_str()
                    .is_some_and(|r| !r.trim().is_empty()) =>
        {
            Ok(())
        }
        _ => Err("Inconsistent core status".into()),
    }
}
fn select(status: &Value, id: &str) -> Result<bool> {
    if status["contexts"][id].as_u64().unwrap_or(0) < 32768 {
        return Err("Missing service model or context below 32K".into());
    }
    match status.get("active") {
        Some(Value::Null) => Ok(true),
        Some(Value::String(k)) if k == id => Ok(false),
        _ => Err("Another model is active or service state is unknown".into()),
    }
}
fn load_request(
    id: &str,
    status: &Value,
    core: Option<&Value>,
    window: u64,
) -> Result<Option<Value>> {
    let cold = select(status, id)?;
    if let Some(s) = core {
        if s.get("active") != status.get("active") || (!cold && s["window"] != window) {
            return Err("Service state changed; refusing to switch".into());
        }
        if cold {
            return Ok(Some(json!({"model":id,"window":window,"idle_only":true})));
        }
    } else if cold {
        return Err(
            "Legacy service cannot guarantee idle-only loading; load in Control Center first"
                .into(),
        );
    }
    Ok(None)
}
fn ensure(id: &str, caps: &Value) -> Result<Value> {
    let mut result = plan(id, caps)?;
    if result["files_present"] != true {
        return Err("Missing local engine or weights".into());
    }
    let core = core_status()?;
    let status = get("/status")?;
    let window = contracts::window(&result["capabilities"], &status["contexts"][id])?;
    if let Some(request) = load_request(id, &status, core.as_ref(), window)? {
        hardware::admit(&hardware::inspect()?)?;
        if service::query("/load", request)?["active"] != id {
            return Err("Model did not start".into());
        }
    }
    let live = get("/monitor")?;
    if live["active"] != id || live["contexts"][id] != status["contexts"][id] {
        return Err("Active model or context changed".into());
    }
    if core.is_some() {
        let after = core_status()?.ok_or("Lost core service")?;
        load_request(id, &live, Some(&after), window)?;
        result["core"] = after;
    }
    result["context"] = live["contexts"][id].clone();
    result["service_profile"] = live["profile"].clone();
    Ok(result)
}
fn run() -> Result<Value> {
    let caps = contracts::validate(
        &serde_json::from_str(ENGINES)?,
        &serde_json::from_str(MODELS)?,
    )?;
    let args: Vec<_> = env::args().skip(1).collect();
    match args.iter().map(String::as_str).collect::<Vec<_>>().as_slice(){
        ["list"]=>Ok(Value::Array(models().as_object().unwrap().keys().map(|k|plan(k,&caps)).collect::<Result<Vec<_>>>()?)),
        ["validate"]=>Ok(json!({"version":1,"valid":true,"engines":engines().as_object().unwrap().len(),"routes":caps["routes"].as_object().unwrap().len()})),
        ["capabilities"]=>Ok(caps),
        ["capabilities",id]=>caps["routes"].get(*id).cloned().ok_or_else(||"Unknown model".into()),
        ["core-status"]=>core_status()?.ok_or_else(||"Legacy service; use rf-core status".into()),
        ["engines"]=>Ok(inventory()),
        ["credits"]=>{print!("{CREDITS}");Ok(Value::Null)},
        ["provenance"]=>Ok(engines()),
        ["plan",id]=>plan(id,&caps),
        ["status"]=>{let b=hardware::inspect()?;let s=get("/status")?; Ok(json!({"service":s,"core":core_status()?,"vram_mib":b.used_mib,"total_mib":b.total_mib,"ram_free_mib":b.available_ram_mib,"hot_c":b.hot_c,"cold_launch_block":hardware::admit(&b).err()}))},
        ["load",id]=>ensure(id,&caps),
        ["ask",id]=>{
            let mut text=String::new();io::stdin().take(65537).read_to_string(&mut text)?;
            if text.trim().is_empty()||text.len()>65536{return Err("Send 1–65536 bytes via stdin".into())}
            ensure(id,&caps)?;
            let mut output=String::new();
            service::call("/v1/chat/completions",json!({"model":id,"messages":[{"role":"user","content":text}],"stream":true,"temperature":0,"max_tokens":1024}),|s,reasoning|if !reasoning{output.push_str(&s);print!("{s}");let _=io::stdout().flush();})?;
            if output.trim().is_empty(){return Err("No visible response within the token limit".into())}
            println!();Ok(Value::Null)
        },
        _=>Err("Usage: rf-core validate | capabilities [MODEL] | list | engines | credits | provenance | status | core-status | plan MODEL | load MODEL | ask MODEL < prompt.txt".into())
    }
}
fn main() {
    match run() {
        Ok(v) if !v.is_null() => println!("{v:#}"),
        Ok(_) => {}
        Err(e) => {
            eprintln!("rf-core: {e}");
            std::process::exit(1)
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn routes() {
        let m = models();
        let caps = contracts::validate(&engines(), &m).unwrap();
        assert_eq!(m.as_object().unwrap().len(), 7);
        let e = inventory();
        assert_eq!(e.as_object().unwrap().len(), 13);
        for (id, v) in e.as_object().unwrap() {
            let name = v["name"].as_str().unwrap();
            assert_eq!(*id, name.to_ascii_lowercase().replace(' ', "-"));
            assert!(CREDITS.contains(&format!("| {name} |")));
        }
        for k in m.as_object().unwrap().keys() {
            for dep in plan(k, &caps).unwrap()["dependencies"].as_array().unwrap() {
                assert!(e[dep.as_str().unwrap()]["name"].is_string())
            }
        }
        assert!(plan("bolt", &caps).is_err())
    }
    #[test]
    fn consistent_snapshot() {
        let mut s = json!({"version":1,"active":null,"window":0,"route":"idle","reason":"","policy":"safe"});
        assert!(check_snapshot(&s).is_ok());
        s["active"] = json!("a");
        assert!(check_snapshot(&s).is_err());
        s["route"] = json!("desktop");
        s["window"] = json!(32768);
        assert!(check_snapshot(&s).is_err());
        s["window"] = json!(32);
        assert!(check_snapshot(&s).is_ok());
    }
    #[test]
    fn transactional_load() {
        let idle = json!({"contexts":{"a":32768},"active":null});
        let warm = json!({"contexts":{"a":32768},"active":"a","window":32});
        let other = json!({"contexts":{"a":32768},"active":"b","window":32});
        assert_eq!(
            load_request("a", &idle, Some(&idle), 32).unwrap(),
            Some(json!({"model":"a","window":32,"idle_only":true}))
        );
        assert!(load_request("a", &idle, None, 32).is_err());
        for core in [None, Some(&warm)] {
            assert!(load_request("a", &warm, core, 32).unwrap().is_none());
        }
        for core in [&warm, &other] {
            assert!(load_request("a", &idle, Some(core), 32).is_err());
        }
        assert!(load_request("a", &other, Some(&other), 32).is_err());
        assert!(load_request("a", &warm, Some(&warm), 64).is_err());
    }
    #[test]
    fn respect_session() {
        let mut s = json!({"contexts":{"a":32768,"b":8192},"active":null});
        assert!(select(&s, "a").unwrap());
        assert!(select(&s, "b").is_err());
        s["active"] = json!("a");
        assert!(!select(&s, "a").unwrap());
        s["active"] = json!("c");
        assert!(select(&s, "a").is_err());
        assert!(select(&json!({}), "a").is_err())
    }
}
