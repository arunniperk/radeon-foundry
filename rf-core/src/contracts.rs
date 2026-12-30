use super::{json, Result, Value, CREDITS};
use std::collections::HashSet;

pub const WINDOWS: [u64; 4] = [32, 64, 128, 256];

const ENGINE_IDS: [(&str, &str); 13] = [
    ("caldera", "rf-hip-stq"),
    ("saloqt", "rf-hip-dspark"),
    ("mofu", "rf-hip-moe"),
    ("strata", "rf-hip-hybrid"),
    ("ncx", "rf-hip-streaming"),
    ("exl3", "rf-hip-vector"),
    ("tabby", "rf-serving"),
    ("llama", "rf-hip-standard"),
    ("boosts", "rf-hip-accelerated"),
    ("octa", "rf-hip-lattice"),
    ("kvmem", "rf-memory"),
    ("poly", "rf-hip-unified"),
    ("valinor", "rf-hip-adaptive"),
];

// Keep launchable combinations independent of the inventory of installed engines.
const ROUTES: [(&str, &str, &str, &str); 7] = [
    ("qwen4-35b", "caldera", "STQ 3-bit", "DFlash2"),
    ("inkling-2-mini", "saloqt", "IQ3_XXS", "DSpark"),
    ("gemma4-26b", "boosts", "QAT Q4_0", "none"),
    ("nemotron-cascade-3-30b", "llama", "IQ4_XS", "none"),
    ("qwen38-122b", "strata", "IQ2_XS", "MTP"),
    ("muse-glimmer-30b", "exl3", "3.0 bpw", "DFlash2"),
    ("mistral5-nano-95b", "exl3", "2.60 bpw", "none"),
];

fn relative(path: &Value) -> bool {
    path.as_str().is_some_and(|s| {
        !s.contains(['\\', '\0'])
            && s.split('/')
                .all(|part| !matches!(part.trim(), "" | "." | ".."))
    })
}

fn paths(items: &Value) -> bool {
    let mut seen = HashSet::new();
    items
        .as_array()
        .is_some_and(|a| !a.is_empty() && a.iter().all(|p| relative(p) && seen.insert(p.as_str())))
}

pub fn validate(engines: &Value, models: &Value) -> Result<Value> {
    let entries = engines.as_object().ok_or("Invalid engine manifest")?;
    for (key, expected) in ENGINE_IDS {
        let e = &engines[key];
        let label = e["label"].as_str().unwrap_or_default();
        let id = label.to_ascii_lowercase().replace(' ', "-");
        if id != expected
            || e["id"] != expected
            || !CREDITS.contains(&format!("| {label} |"))
            || !["name", "role"]
                .iter()
                .all(|&k| e[k].as_str().is_some_and(|s| !s.trim().is_empty()))
            || !relative(&e["source"])
            || !paths(&e["artifacts"])
        {
            return Err(format!("Invalid engine entry: {key}").into());
        }
    }
    if entries.len() != ENGINE_IDS.len()
        || models.as_object().map(|m| m.len()) != Some(ROUTES.len())
    {
        return Err("Unexpected engine or route count for v1".into());
    }
    let mut routes = json!({});
    for (model, backend, format, draft) in ROUTES {
        let m = &models[model];
        let exl = backend == "exl3";
        let deps_ok = if exl {
            m["needs"] == json!(["tabby"]) && entries.contains_key("tabby")
        } else {
            m.get("needs").is_none() || m["needs"] == json!([])
        };
        if !entries.contains_key(backend)
            || m["backend"] != backend
            || m["format"] != format
            || !deps_ok
            || !paths(&m["weights"])
            || !m["reason"].as_str().is_some_and(|s| !s.trim().is_empty())
        {
            return Err(format!("Invalid v1 route: {model}").into());
        }
        routes[model] = json!({"version":1,"model":model,"engine":engines[backend]["id"],
            "server":engines[if exl {"tabby"} else {backend}]["id"],"format":format,
            "draft":draft,"stream":true,"chat":true,"windows_ki":WINDOWS,
            "reserved_above_32k":if exl {256} else {0},"reason":m["reason"]});
    }
    Ok(json!({"version":1,"routes":routes}))
}

pub fn window(route: &Value, tokens: &Value) -> Result<u64> {
    let reserve = route["reserved_above_32k"]
        .as_u64()
        .ok_or("Missing route capacity")?;
    WINDOWS
        .into_iter()
        .find(|&k| tokens.as_u64() == Some(k * 1024 - if k > 32 { reserve } else { 0 }))
        .ok_or_else(|| "Unsupported saved context for route".into())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{engines, models};

    #[test]
    fn capacities() {
        let c = validate(&engines(), &models()).unwrap();
        for (id, r) in c["routes"].as_object().unwrap() {
            assert_eq!(r["model"], *id);
            assert_eq!(r["version"], 1);
            assert_eq!(window(r, &json!(32768)).unwrap(), 32);
            assert!(window(r, &json!(32767)).is_err());
            let exl = r["server"] == "rf-serving";
            assert_eq!(window(r, &json!(261888)).is_ok(), exl);
            assert_eq!(window(r, &json!(262144)).is_ok(), !exl);
        }
    }

    #[test]
    fn invalid_manifests() {
        for bad in [
            json!([]),
            json!(["../escape"]),
            json!(["/absolute"]),
            json!([1]),
            json!(["a", "a"]),
        ] {
            let mut e = engines();
            e["octa"]["artifacts"] = bad;
            assert!(validate(&e, &models()).is_err());
        }
        let mut e = engines();
        e["octa"] = e["llama"].clone();
        assert!(validate(&e, &models()).is_err());
        for (key, value) in [
            ("needs", json!([])),
            ("format", json!("GGUF")),
            ("backend", json!("valinor")),
            ("weights", json!(["../x"])),
        ] {
            let mut m = models();
            m["muse-glimmer-30b"][key] = value;
            assert!(validate(&engines(), &m).is_err());
        }
    }
}
