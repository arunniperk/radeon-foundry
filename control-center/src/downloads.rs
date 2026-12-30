use super::*;

#[derive(PartialEq, Default)]
enum Request {
    #[default]
    Idle,
    Poll,
    Start,
}

#[derive(Default)]
pub(super) struct Downloads {
    state: Value,
    setup_sent: bool,
    pending: Request,
    start: Option<String>,
    repair: bool,
    next_poll: Option<Instant>,
    poll_error: String,
    start_error: String,
    last_start: Option<String>,
    search: String,
    readiness: Option<bool>,
    choices: std::collections::HashMap<String, String>,
}

fn profile(model: &Value, id: &str) -> Option<(&'static str, u32)> {
    let name = match id {
        "standard" => "Standard",
        "speed" => "Maximum Speed",
        "quality" => "Maximum Quality",
        "long" => "Long Context",
        _ => return None,
    };
    let entry = model["profiles"]
        .as_array()?
        .iter()
        .find(|p| p["id"] == id)?;
    let k = match entry["window"].as_u64()? {
        k @ (32 | 64 | 128 | 256) => k as u32,
        _ => return None,
    };
    Some((name, k))
}

fn update_summary(updates: &Value, now: u64) -> String {
    let checked = updates["checked_at"].as_u64().unwrap_or_default();
    let status = if updates["checking"] == true {
        "Checking…".into()
    } else if checked == 0 {
        "Awaiting first check".into()
    } else {
        let minutes = now.saturating_sub(checked) / 60;
        if minutes == 0 {
            "Checked just now".into()
        } else {
            format!("Checked {minutes} min ago")
        }
    };
    format!(
        "{status} · RF HIP engines changed: {} · Unavailable: {} · App: {}",
        updates["changed_engines"].as_u64().unwrap_or_default(),
        updates["unavailable"].as_u64().unwrap_or_default(),
        display_label(updates["app"].as_str().unwrap_or("Unknown"))
    )
}

fn pin_label(model: &Value) -> String {
    static CATALOG: std::sync::OnceLock<Value> = std::sync::OnceLock::new();
    let catalog = CATALOG.get_or_init(|| {
        serde_json::from_str(include_str!("../../runtime/model_catalog05.json"))
            .expect("bundled model catalog")
    });
    let id = model["id"].as_str().unwrap_or_default();
    let Some(files) = catalog[id]["files"].as_array() else {
        return "No bundled pin".into();
    };
    let bytes: u64 = files.iter().filter_map(|f| f["size"].as_u64()).sum();
    if model["bytes"] != bytes {
        return "Size differs from bundled manifest".into();
    }
    // Separate assistants may have a different pinned revision.
    let mut revisions = Vec::new();
    for file in files {
        let Some(pin) = file["url"]
            .as_str()
            .and_then(|url| url.split_once("/resolve/")?.1.get(..10))
        else {
            return "No bundled pin".into();
        };
        if !revisions.contains(&pin) {
            revisions.push(pin);
        }
    }
    let unit = if files.len() == 1 { "file" } else { "files" };
    format!("{} {unit} · Pinned: {}", files.len(), revisions.join(", "))
}

fn storage(models: &[Value]) -> (usize, u64, u64) {
    let mut ready = 0;
    let mut verified = 0;
    let mut total = 0;
    for model in models {
        let bytes = model["bytes"].as_u64().unwrap_or_default();
        total += bytes;
        if model["ready"] == true {
            ready += 1;
            verified += bytes;
        }
    }
    (ready, verified, total)
}

fn size(bytes: u64) -> String {
    for (unit, divisor) in [("GiB", 1 << 30), ("MiB", 1 << 20), ("KiB", 1024)] {
        if bytes >= divisor {
            return format!("{:.2} {unit}", bytes as f64 / divisor as f64);
        }
    }
    format!("{bytes} B")
}

impl Downloads {
    fn model(&self, id: &str) -> Option<&Value> {
        self.state["models"]
            .as_array()?
            .iter()
            .find(|m| m["id"] == id)
    }

    pub(super) fn saved(&self, id: &str) -> Option<(&'static str, u32)> {
        let model = self.model(id)?;
        profile(model, model["profile"].as_str()?)
    }

    pub(super) fn quick_profile(&mut self, ui: &mut Ui, id: &str, locked: bool) {
        let Some(model) = self.model(id) else { return };
        let saved = model["profile"].as_str().unwrap_or("standard");
        let mut choice = saved.to_owned();
        ui.label("Profile");
        ui.add_enabled_ui(
            !locked
                && self.ready(id) == Some(true)
                && self.pending != Request::Start
                && self.start.is_none()
                && self.state["busy"] != true,
            |ui| {
                ComboBox::from_id_salt("quick-profile")
                    .width(ui.available_width())
                    .selected_text(profile(model, saved).map_or("Standard", |p| p.0))
                    .show_ui(ui, |ui| {
                        for key in ["standard", "speed", "quality", "long"] {
                            if let Some((name, k)) = profile(model, key) {
                                ui.selectable_value(
                                    &mut choice,
                                    key.to_owned(),
                                    format!("{name} · {k}K"),
                                );
                            }
                        }
                    });
            },
        );
        if choice != saved {
            self.choices.insert(id.into(), choice);
            self.start = Some(id.into());
            self.repair = false;
        }
        if self.pending == Request::Start || self.start.is_some() {
            ui.small("Applying selection…");
        }
        if !self.start_error.is_empty() {
            ui.colored_label(RED, &self.start_error);
        }
    }
    pub(super) fn ready(&self, id: &str) -> Option<bool> {
        self.model(id)?["ready"].as_bool()
    }

    fn request(&mut self, now: Instant) -> Option<Value> {
        if self.pending != Request::Idle
            || (self.start.is_none() && self.next_poll.is_some_and(|t| now < t))
        {
            return None;
        }
        Some(match self.start.take() {
            Some(id) => {
                self.pending = Request::Start;
                let mut body = json!({"id": id});
                if let Some(model) = self.model(&id).filter(|_| !self.repair) {
                    let choice = self
                        .choices
                        .get(&id)
                        .map(String::as_str)
                        .or_else(|| model["profile"].as_str())
                        .unwrap_or("standard");
                    if profile(model, choice).is_some() {
                        body["profile"] = json!(choice);
                    }
                }
                self.last_start = Some(id);
                body
            }
            None => {
                self.pending = Request::Poll;
                Value::Null
            }
        })
    }

    pub(super) fn tick(&mut self, tx: &Sender<Event>) {
        if let Some(body) = self.request(Instant::now()) {
            let tx = tx.clone();
            std::thread::spawn(move || {
                let result = query(DOWNLOADS, body).map_err(|e| e.to_string());
                let _ = tx.send(Event::Downloads(result));
            });
        }
    }

    pub(super) fn receive(
        &mut self,
        result: std::result::Result<Value, String>,
    ) -> [bool; MODELS.len()] {
        let before = MODELS.map(|m| self.saved(m.0));
        let posting = self.pending == Request::Start;
        let confirmed = posting
            && !std::mem::take(&mut self.repair)
            && result
                .as_ref()
                .is_ok_and(|s| s["error"].as_str().unwrap_or_default().is_empty());
        self.pending = Request::Idle;
        match result {
            Ok(state) => {
                self.poll_error.clear();
                if posting || state["busy"] == true {
                    self.start_error.clear();
                }
                self.state = state;
                for model in self.state["models"].as_array().into_iter().flatten() {
                    if let Some(id) = model["id"].as_str() {
                        if self.choices.get(id).is_some_and(|p| {
                            model["profile"] == p.as_str() || profile(model, p).is_none()
                        }) {
                            self.choices.remove(id);
                        }
                    }
                }
                // Wait for an idle service; never replay a POST after a lost response.
                if !self.setup_sent && self.state["busy"] == false {
                    self.setup_sent = true;
                    self.start = Some("engines".into());
                }
            }
            Err(e) if posting => {
                self.start_error = format!("Could not confirm request: {}", display_label(&e))
            }
            Err(e) => {
                self.poll_error = format!(
                    "Downloads unavailable: {}. Reconnecting…",
                    display_label(&e)
                )
            }
        }
        let seconds = if self.state["busy"] == true
            || self.state["updates"]["checking"] == true
            || !self.poll_error.is_empty()
            || posting
        {
            1
        } else {
            10
        };
        self.next_poll = Some(Instant::now() + Duration::from_secs(seconds));
        std::array::from_fn(|i| {
            let id = MODELS[i].0;
            before[i] != self.saved(id)
                || (confirmed
                    && self.last_start.as_deref() == Some(id)
                    && !self.choices.contains_key(id))
        })
    }

    pub(super) fn show(&mut self, ui: &mut Ui) {
        if !self.poll_error.is_empty() {
            ui.colored_label(RED, &self.poll_error);
        }
        if self.state.is_null() {
            ui.spinner();
            muted(ui, "Checking engine and model files…");
            return;
        }
        let state = &self.state;
        let busy = state["busy"] == true;
        let enabled = !busy
            && self.pending == Request::Idle
            && self.start.is_none()
            && self.poll_error.is_empty();
        let error = state["error"].as_str().unwrap_or_default();
        let mut action = None;
        let mut repair = false;
        let frame = if ui.visuals().dark_mode {
            card()
        } else {
            Frame::group(ui.style())
        };
        frame.show(ui, |ui| {
            ui.set_min_width(ui.available_width());
            title(ui, "Engine setup");
            let updates = &state["updates"];
            if updates.is_object() {
                ui.horizontal_wrapped(|ui| {
                    if ui
                        .add_enabled(
                            enabled && updates["checking"] != true,
                            Button::new("Check for updates"),
                        )
                        .clicked()
                    {
                        action = Some("updates".into());
                    }
                    let now = std::time::SystemTime::now()
                        .duration_since(std::time::UNIX_EPOCH)
                        .unwrap_or_default()
                        .as_secs();
                    ui.label(update_summary(updates, now));
                });
            }
            muted(
                ui,
                "Each model includes its engine. Shared files are installed once.",
            );
            let mut missing = false;
            ui.horizontal_wrapped(|ui| {
                ui.spacing_mut().item_spacing.x = 16.;
                for engine in state["engines"].as_array().into_iter().flatten() {
                    let name = engine["name"].as_str().unwrap_or_default();
                    let ready = engine["ready"] == true;
                    missing |= !ready;
                    let status = if ready { "Ready" } else { "Pending" };
                    ui.add(
                        Label::new(RichText::new(format!("●  {name} · {status}")).color(
                            if ready {
                                if ui.visuals().dark_mode {
                                    GREEN
                                } else {
                                    Color32::from_rgb(0, 105, 63)
                                }
                            } else {
                                MUTED
                            },
                        ))
                        .extend(),
                    );
                }
            });
            if busy || self.start.is_some() || self.pending == Request::Start {
                ui.spinner();
            }
            if let Some(message) = state["message"].as_str().filter(|s| !s.is_empty()) {
                ui.label(message);
            }
            for e in [error, &self.start_error] {
                if !e.is_empty() {
                    ui.colored_label(RED, e);
                }
            }
            if missing
                && state["models"]
                    .as_array()
                    .into_iter()
                    .flatten()
                    .any(|m| m["missing_bytes"] == 0 && m["engine_ready"] == false)
                && ui
                    .add_enabled(enabled, Button::new("Retry engine setup"))
                    .clicked()
            {
                action = Some("engines".to_owned());
            }
        });
        let models = state["models"]
            .as_array()
            .map(Vec::as_slice)
            .unwrap_or_default();
        let (ready, verified, total) = storage(models);
        title(ui, "Model library");
        ui.strong(format!(
            "{ready} of {} ready · {} verified / {} catalog",
            models.len(),
            size(verified),
            size(total)
        ));
        muted(ui, "Verified storage counts source files in ready models only. Engines, prepared copies and partial downloads are excluded.");
        muted(ui, "Pins show bundled revisions. Update checks run automatically. Profiles take effect on the next load.");
        muted(ui, "Repair runs setup again, reuses verified files and may download missing files. Conflicting files are preserved.");
        ui.horizontal_wrapped(|ui| {
            ui.add(
                TextEdit::singleline(&mut self.search)
                    .desired_width(275.)
                    .hint_text("Search models, formats, engines or pins"),
            );
            for (value, label) in [
                (None, "All models"),
                (Some(true), "Ready"),
                (Some(false), "Needs setup"),
            ] {
                ui.selectable_value(&mut self.readiness, value, label);
            }
        });
        let term = self.search.trim().to_lowercase();
        let mut matched = false;
        for model in models {
            let Some(id) = model["id"].as_str() else {
                continue;
            };
            let total = model["bytes"].as_u64().unwrap_or_default();
            let left = model["missing_bytes"].as_u64().unwrap_or_default();
            let name = model["name"].as_str().unwrap_or(id);
            let format = model["format"].as_str().unwrap_or_default();
            let engine = model["engine"].as_str().unwrap_or("RF HIP");
            let pin = pin_label(model);
            let ready = model["ready"] == true;
            let saved = model["profile"].as_str().unwrap_or("standard");
            let mut choice = self
                .choices
                .get(id)
                .cloned()
                .unwrap_or_else(|| saved.to_owned());
            if self.readiness.is_some_and(|filter| filter != ready)
                || ![name, format, engine, &pin]
                    .iter()
                    .any(|s| s.to_lowercase().contains(&term))
            {
                continue;
            }
            matched = true;
            ui.add_space(5.);
            ui.separator();
            ui.horizontal_wrapped(|ui| {
                ui.strong(name);
                muted(ui, format!("{format}   /   {} total", size(total)));
                match model["upstream"].as_str() {
                    Some("changed") => {
                        ui.strong("Update available");
                    }
                    Some("checking") => muted(ui, "Checking…"),
                    Some("current") => muted(ui, "Up to date"),
                    _ => muted(ui, "Update status unknown"),
                }
                if ready {
                    ui.colored_label(
                        if ui.visuals().dark_mode {
                            GREEN
                        } else {
                            Color32::from_rgb(0, 105, 63)
                        },
                        "✓  Ready",
                    );
                }
            });
            ui.horizontal_wrapped(|ui| {
                if let Some((name, _)) = profile(model, &choice) {
                    ui.label("Profile");
                    ui.add_enabled_ui(
                        !busy && self.pending != Request::Start && self.start.is_none(),
                        |ui| {
                            ComboBox::from_id_salt(("profile", id))
                                .width(156.)
                                .selected_text(name)
                                .show_ui(ui, |ui| {
                                    for p in model["profiles"].as_array().into_iter().flatten() {
                                        let key = p["id"].as_str().unwrap_or_default();
                                        if let Some((label, k)) = profile(model, key) {
                                            ui.selectable_value(
                                                &mut choice,
                                                key.to_owned(),
                                                format!("{label} · {k}K"),
                                            );
                                        }
                                    }
                                });
                        },
                    );
                    if let Some((_, k)) = profile(model, &choice) {
                        ui.label(format!("{k}K"));
                    }
                    if choice != saved {
                        self.choices.insert(id.into(), choice.clone());
                    } else {
                        self.choices.remove(id);
                    }
                    if ready
                        && ui
                            .add_enabled(enabled, Button::new("Apply profile"))
                            .clicked()
                    {
                        action = Some(id.to_owned());
                    }
                }
                if busy && state["active"] == id {
                    if left == 0 {
                        ui.label("Verifying and preparing…");
                    } else {
                        ui.label(format!("Downloading · {} remaining", size(left)));
                    }
                } else {
                    let failed = self.last_start.as_deref() == Some(id)
                        && (!error.is_empty() || !self.start_error.is_empty());
                    let verb = if failed {
                        "Retry"
                    } else if ready {
                        "Repair"
                    } else if left == 0 && model["engine_ready"] == false {
                        "Install engine"
                    } else if left == 0 {
                        "Verify & repair"
                    } else if left < total {
                        "Resume"
                    } else {
                        "Download"
                    };
                    let label = if left == 0 {
                        verb.to_owned()
                    } else {
                        format!("{verb} {}", size(left))
                    };
                    let button = Button::new(label);
                    if ui
                        .add_enabled(
                            enabled && (!ready || choice == saved),
                            if ready { button } else { button.fill(ACCENT) },
                        )
                        .clicked()
                    {
                        repair = ready;
                        action = Some(id.to_owned());
                    }
                }
            });
            if let Some(description) = model["profiles"]
                .as_array()
                .and_then(|ps| ps.iter().find(|p| p["id"] == choice))
                .and_then(|p| p["description"].as_str())
            {
                muted(ui, display_label(description));
            }
            muted(
                ui,
                format!(
                    "{engine} · {} · {pin}",
                    if model["engine_ready"] == true {
                        "Engine ready"
                    } else {
                        "Engine included"
                    }
                ),
            );
            if busy && state["active"] == id && total > 0 && left > 0 {
                ui.add(
                    ProgressBar::new(total.saturating_sub(left) as f32 / total as f32)
                        .fill(RED)
                        .desired_height(6.),
                );
            }
        }
        if !matched {
            muted(
                ui,
                "No matching models. Try another search or readiness filter.",
            );
        }
        if action.is_some() {
            self.start = action;
            self.repair = repair;
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn status(active: &str) -> Value {
        json!({"busy": !active.is_empty(), "active": active, "message":"", "error":"",
            "engines":[{"name":"HIP", "ready":false}],
            "models":[{"id":"m", "name":"Model", "format":"Q4", "ready":false,
                "bytes":5368709120u64,"missing_bytes":1024,"url":"https://huggingface.co/example/m"}]})
    }

    #[test]
    fn profiles_sync_on_confirmation_without_clobbering_manual_context() {
        for v2 in [false, true] {
            let ctx = Context::default();
            let mut app = Studio::new(&ctx);
            if v2 {
                app.init_lab(&ctx);
            }
            app.downloads = Some(Downloads {
                setup_sent: true,
                ..Default::default()
            });
            let id = MODELS[0].0;
            let mut state = status("");
            state["models"][0] = json!({"id":id, "ready":true, "profile":"standard", "profiles":[
                {"id":"standard","window":32}, {"id":"speed","window":32},
                {"id":"quality","window":64}, {"id":"long","window":128}]});
            let publish = |app: &mut Studio, state: &Value| {
                app.tx.send(Event::Downloads(Ok(state.clone()))).unwrap();
                app.receive();
            };
            publish(&mut app, &state);
            app.window = 256;
            app.lab.windows[0] = 256;
            let d = app.downloads.as_mut().unwrap();
            d.choices.insert(id.into(), "long".into());
            publish(&mut app, &state);
            assert_eq!((app.window, app.lab.windows[0]), (256, 256));
            let d = app.downloads.as_mut().unwrap();
            d.start = Some(id.into());
            assert_eq!(
                d.request(Instant::now()),
                Some(json!({"id":id,"profile":"long"}))
            );
            state["models"][0]["profile"] = json!("long");
            publish(&mut app, &state);
            app.lab_sync(&json!({"contexts":{id:32768}}));
            assert_eq!((app.window, app.lab.windows[0]), (128, 128));
            assert_eq!(
                app.downloads.as_ref().unwrap().saved(id),
                Some(("Long Context", 128))
            );
        }
    }

    #[test]
    fn install_with_profile_and_refresh_updates() {
        let mut d = Downloads {
            setup_sent: true,
            ..Default::default()
        };
        let mut state = status("");
        state["models"][0]["profiles"] = json!([{"id":"speed","window":32}]);
        d.receive(Ok(state.clone()));
        d.choices.insert("m".into(), "speed".into());
        d.start = Some("m".into());
        assert_eq!(
            d.request(Instant::now()),
            Some(json!({"id":"m","profile":"speed"}))
        );
        state["models"][0]["profile"] = json!("speed");
        state["models"][0]["ready"] = json!(true);
        d.receive(Ok(state.clone()));
        d.start = Some("m".into());
        d.repair = true;
        assert_eq!(d.request(Instant::now()), Some(json!({"id":"m"})));
        d.receive(Ok(state.clone()));
        d.start = Some("updates".into());
        assert_eq!(d.request(Instant::now()), Some(json!({"id":"updates"})));
        state["updates"] = json!({"checking":true,"checked_at":100,"changed_engines":1,"unavailable":2,"app":"current"});
        d.receive(Ok(state.clone()));
        assert_eq!(d.request(d.next_poll.unwrap()), Some(Value::Null));
        d.receive(Ok(state.clone()));
        assert!(d.next_poll.unwrap() <= Instant::now() + Duration::from_secs(1));
        state["updates"]["checking"] = json!(false);
        assert!(update_summary(&state["updates"], 220).contains("2 min ago"));
    }

    #[test]
    fn verified_storage_excludes_partial_and_unprepared_models() {
        let rows = json!([{"ready":true,"bytes":100}, {"ready":false,"bytes":50,"missing_bytes":0},
                          {"ready":false,"bytes":20,"missing_bytes":10}]);
        assert_eq!(storage(rows.as_array().unwrap()), (1, 100, 170));
    }

    #[test]
    fn pins_cover_assistants_without_exposing_sources() {
        let catalog: Value =
            serde_json::from_str(include_str!("../../runtime/model_catalog05.json")).unwrap();
        let files = catalog["inkling-2-mini"]["files"].as_array().unwrap();
        let bytes: u64 = files.iter().map(|f| f["size"].as_u64().unwrap()).sum();
        let label = pin_label(&json!({"id":"inkling-2-mini", "bytes":bytes}));
        assert!(label.contains(", ") && !label.contains('/'));
        assert!(pin_label(&json!({"id":"inkling-2-mini", "bytes":1})).contains("differs"));
        assert_eq!(pin_label(&json!({"id":"other"})), "No bundled pin");
    }

    #[test]
    fn setup_once_after_service_becomes_idle_even_if_response_lost() {
        let mut d = Downloads::default();
        let now = Instant::now();
        assert_eq!(d.request(now), Some(Value::Null));
        assert_eq!(d.request(now), None);
        d.receive(Err("offline".into()));
        assert_eq!(d.request(d.next_poll.unwrap()), Some(Value::Null));
        d.receive(Ok(status("m")));
        assert_eq!(d.request(d.next_poll.unwrap()), Some(Value::Null));
        d.receive(Ok(status("")));
        assert_eq!(d.request(now), Some(json!({"id":"engines"})));
        d.receive(Err("lost reply".into()));
        assert!(d.start_error.contains("lost reply"));
        for response in [Err("offline".into()), Ok(status("")), Ok(status(""))] {
            assert_eq!(d.request(d.next_poll.unwrap()), Some(Value::Null));
            d.receive(response);
            assert!(d.start.is_none());
        }
    }

    #[test]
    fn model_requires_explicit_action_and_polls_until_ready() {
        let mut d = Downloads::default();
        let now = Instant::now();
        assert_eq!(d.request(now), Some(Value::Null));
        d.receive(Ok(status("")));
        assert_eq!(d.request(now), Some(json!({"id":"engines"})));
        d.receive(Ok(status("engines")));
        assert_eq!(d.request(d.next_poll.unwrap()), Some(Value::Null));
        d.receive(Ok(status("")));
        assert_eq!(d.ready("m"), Some(false));
        assert_eq!(d.request(now), None);
        d.start = Some("m".into());
        assert_eq!(d.request(now), Some(json!({"id":"m"})));
        d.receive(Ok(status("m")));
        assert_eq!(d.request(d.next_poll.unwrap()), Some(Value::Null));
        let mut done = status("");
        done["models"][0]["ready"] = json!(true);
        d.receive(Ok(done));
        assert_eq!(d.ready("m"), Some(true));
        assert_eq!(size(5368709120), "5.00 GiB");
        assert_eq!(size(1024), "1.00 KiB");
    }
}
