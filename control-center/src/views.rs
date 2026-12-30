use super::*;
pub fn screens() -> Value {
    fs::read(home().join("RadeonFoundry/Profiles/B/octa-screen.json"))
        .ok()
        .and_then(|raw| serde_json::from_slice(&raw).ok())
        .unwrap_or(Value::Null)
}
fn comparison_label(label: &str) -> String {
    let label = display_label(label);
    if label.starts_with("E8P12") || label.starts_with("Fast Mix") {
        format!("RF HIP Lattice / {label}")
    } else {
        label
    }
}

pub(super) fn highlight(code: &str) -> eg::text::LayoutJob {
    let mut job = eg::text::LayoutJob::default();
    for token in code.split_inclusive(|c: char| !c.is_alphanumeric() && c != '_') {
        let word = token.trim_end_matches(|c: char| !c.is_alphanumeric() && c != '_');
        let color = match word {
            "fn" | "def" | "import" | "from" | "use" | "struct" | "class" | "pub" | "return"
            | "let" | "mut" | "for" | "if" | "else" | "while" | "in" | "function" | "const"
            | "async" | "await" | "match" => Color32::from_rgb(255, 117, 143),
            "True" | "False" | "None" | "true" | "false" | "null" => GREEN,
            _ if word.parse::<u64>().is_ok() => Color32::from_rgb(248, 200, 124),
            _ => Color32::from_rgb(198, 222, 245),
        };
        job.append(token, 0., TextFormat::simple(FontId::monospace(14.), color));
    }
    job
}
fn text(v: &Value) -> &str {
    v.as_str().unwrap_or("—")
}
fn fences(answer: &str) -> Vec<(&str, &str)> {
    answer
        .split("```")
        .skip(1)
        .step_by(2)
        .filter_map(|part| part.split_once('\n'))
        .collect()
}
fn file(save: bool) -> Option<std::path::PathBuf> {
    let mut cmd = Command::new("zenity");
    cmd.arg("--file-selection");
    if save {
        cmd.args(["--save", "--confirm-overwrite", "--filename=reply.txt"]);
    }
    let out = cmd.output().ok()?;
    out.status
        .success()
        .then(|| String::from_utf8_lossy(&out.stdout).trim_end().into())
}
fn save(body: &str) -> String {
    if let Some(p) = file(true) {
        if p.exists() {
            return "Choose a new filename to protect existing files.".into();
        }
        use std::{io::Write, os::unix::fs::OpenOptionsExt};
        return fs::OpenOptions::new()
            .create_new(true)
            .write(true)
            .mode(0o600)
            .open(p)
            .and_then(|mut f| f.write_all(body.as_bytes()))
            .map_or_else(|e| e.to_string(), |_| "File saved".into());
    }
    "Save cancelled".into()
}
impl Studio {
    pub(super) fn meters(&self, ui: &mut Ui) {
        let b = &self.board;
        card().show(ui, |ui| {
            ui.columns(4, |cols| {
                for (col, (name, n, max, unit)) in cols.iter_mut().zip([
                    ("GPU memory", b.used, b.total, "GiB"),
                    ("System RAM", b.ram - b.available, b.ram, "GiB"),
                    ("GPU load", b.load, 100., "%"),
                    ("Board power", b.watts, 350., "W"),
                ]) {
                    muted(col, name);
                    title(
                        col,
                        &if n.is_finite() {
                            format!("{n:.1} {unit}")
                        } else {
                            "—".into()
                        },
                    );
                    col.add(
                        ProgressBar::new(if n.is_finite() { n / max.max(1.) } else { 0. })
                            .desired_height(5.)
                            .fill(RED),
                    );
                }
            });
        });
    }
    fn graph(&self, ui: &mut Ui) {
        card().show(ui,|ui|{ui.horizontal(|ui|{title(ui,"GPU activity");
ui.with_layout(Layout::right_to_left(Align::Center),|ui|muted(ui,"90 samples    /    0–100%"));
});
    let(r,_)=ui.allocate_exact_size(vec2(ui.available_width(),(ui.available_height()-110.).clamp(115.,240.)),Sense::hover());
let p=ui.painter();
    for i in 0..5{let y=r.top()+r.height()*i as f32/4.;
p.hline(r.x_range(),y,Stroke::new(1_f32,EDGE));
}
    let dx=r.width()/89.;
let mut prev=None;
for(i,&n) in self.history.iter().rev().enumerate(){if !n.is_finite(){continue}let pt=pos2(r.right()-dx*i as f32,r.bottom()-r.height()*n/100.);
if let Some(l)=prev{p.line_segment([pt,l],Stroke::new(2_f32,RED));
}else{p.circle_filled(pt,4.,RED);
}prev=Some(pt);
}
    let b=&self.board;
muted(ui,format!("GPU  {:.0} °C       Hotspot  {:.0} °C       Memory  {:.0} °C       Fan  {:.0} RPM",b.temps[0],b.temps[1],b.temps[2],b.fan));
    let d=&self.data;
let last=if d["current"]["model"].is_string(){&d["current"]}else{&d["rows"][0]};
ui.strong(format!("{} requests     /     {}     /     {} output tokens",d["count"].as_u64().unwrap_or(0),rate(last),last["output"].as_u64().unwrap_or(0)));
});
    }
    pub fn overview(&mut self, ui: &mut Ui) {
        let loaded = !self.active().is_empty();
        let hero = card().show(ui, |ui| {
            ui.set_min_width(ui.available_width());
            ui.set_min_height(154.);
            let r = ui.max_rect();
            let pos = Rect::from_min_size(pos2(r.right() - 220., r.top() - 4.), vec2(220., 156.));
            ui.painter().image(
                self.gpu.id(),
                pos,
                Rect::from_min_max(Pos2::ZERO, pos2(1., 1.)),
                Color32::WHITE,
            );
            ui.set_max_width(r.width() - 235.);
            ui.colored_label(RED, "Local inference");
            ui.label(RichText::new(self.name()).size(28.).strong());
            if loaded {
                muted(
                    ui,
                    format!(
                        "{} tokens    /    {}    /    {}",
                        self.data["contexts"][self.active()],
                        self.data["core"]["route"].as_str().unwrap_or_else(|| MODELS
                            .iter()
                            .find(|m| m.0 == self.active())
                            .map_or("—", |m| m.2)),
                        text(&self.data["profile"])
                    ),
                )
            } else {
                muted(ui, "Choose a model to start a local session.")
            }
            ui.add_space(4.);
            ui.horizontal(|ui| {
                if button(
                    ui,
                    if loaded {
                        "Switch model"
                    } else {
                        "Choose a model"
                    },
                    true,
                ) {
                    self.page = 1
                }
                if button(ui, "Open chat", false) {
                    self.page = 2
                }
            });
        });
        let r = hero.response.rect;
        ui.painter().vline(
            r.left() + 1.,
            r.top() + 10.0..=r.bottom() - 10.,
            Stroke::new(3_f32, RED),
        );
        ui.add_space(5.);
        self.meters(ui);
        ui.add_space(5.);
        self.graph(ui);
    }
    pub(super) fn effective_temp(&self) -> f32 {
        if !self.temp_changed
            && ((self.active().is_empty()
                && self.coding_limit().is_some()
                && !self.predicts_fallback()
                && !self.prefer_standard())
                || matches!(
                    self.data["core"]["route"].as_str(),
                    Some("RF HIP Direct" | "RF HIP Rapid")
                ))
        {
            0.0
        } else {
            self.temp
        }
    }
    pub fn models(&mut self, ui: &mut Ui) {
        if let Some(downloads) = &mut self.downloads {
            ui.horizontal(|ui| {
                if ui
                    .selectable_label(self.show_downloads, "Setup & downloads")
                    .clicked()
                {
                    self.show_downloads = true;
                }
                if ui
                    .selectable_label(!self.show_downloads, "Load a model")
                    .clicked()
                {
                    self.show_downloads = false;
                }
            });
            if self.show_downloads {
                downloads.show(ui);
                return;
            }
        }
        let ready = self.connected;
        ui.columns(2, |cols| {
            let installed = |id: &str, dir: &str| {
                self.downloads
                    .as_ref()
                    .and_then(|d| d.ready(id))
                    .unwrap_or_else(|| home().join("Models").join(dir).is_dir())
            };
            let left = &mut cols[0];
            left.horizontal(|ui| {
                let clear = !self.search.is_empty();
                ui.add(
                    TextEdit::singleline(&mut self.search)
                        .hint_text("Search by name, engine or format")
                        .desired_width(
                            (ui.available_width() - if clear { 102. } else { 30. }).max(120.),
                        )
                        .margin(vec2(12., 10.)),
                );
                if clear && ui.button("Clear").clicked() {
                    self.search.clear()
                }
            });
            let query = self.search.trim().to_lowercase();
            let mut found = 0;
            for (i, &(id, name, engine, dir, _, details)) in MODELS.iter().enumerate() {
                if !format!("{id} {name} {engine} {details}")
                    .to_lowercase()
                    .contains(&query)
                {
                    continue;
                }
                found += 1;
                let selected = i == self.selected;
                let (r, response) =
                    left.allocate_exact_size(vec2(left.available_width(), 68.), Sense::click());
                let response = response.on_hover_cursor(CursorIcon::PointingHand);
                let paint = left.painter();
                paint.rect_filled(
                    r,
                    7.,
                    if selected {
                        Color32::from_rgb(55, 26, 37)
                    } else if response.hovered() || response.has_focus() {
                        EDGE
                    } else {
                        PANEL
                    },
                );
                if selected {
                    paint.rect_filled(
                        Rect::from_min_size(r.min + vec2(0., 9.), vec2(3., 50.)),
                        2.,
                        RED,
                    );
                }
                let active = ready && self.active() == id;
                let status = if active {
                    Some(("Ready", GREEN))
                } else if !installed(id, dir) {
                    Some(("Setup needed", RED))
                } else {
                    None
                };
                let text = paint.with_clip_rect(Rect::from_min_max(
                    r.min,
                    r.max - vec2(if status.is_some() { 74. } else { 12. }, 0.),
                ));
                text.text(
                    r.min + vec2(16., 12.),
                    Align2::LEFT_TOP,
                    name,
                    FontId::proportional(17.),
                    Color32::WHITE,
                );
                text.text(
                    r.min + vec2(16., 37.),
                    Align2::LEFT_TOP,
                    engine,
                    FontId::proportional(14.),
                    MUTED,
                );
                if let Some((caption, color)) = status {
                    paint.text(
                        r.right_center() - vec2(13., 0.),
                        Align2::RIGHT_CENTER,
                        caption,
                        FontId::proportional(13.),
                        color,
                    );
                }
                if response.clicked() && self.selected != i {
                    self.selected = i;
                    if let Some((_, k)) = self.downloads.as_ref().and_then(|d| d.saved(MODELS[i].0))
                    {
                        self.window = k;
                    }
                }
            }
            if found == 0 {
                muted(left, "No matches. Clear the search to see all models.");
            }
            let ui = &mut cols[1];
            let (id, name, engine, dir, ram, details) = MODELS[self.selected];
            let folder = home().join("Models").join(dir);
            let ok = installed(id, dir) && self.data["contexts"][id].is_number();
            card().show(ui, |ui| {
                ui.set_min_width(ui.available_width());
                ui.horizontal(|ui| {
                    title(ui, name);
                });
                muted(ui, format!("{engine}   /   {details}"));
                if let Some((label, k)) = self.downloads.as_ref().and_then(|d| d.saved(id)) {
                    muted(ui, format!("Saved profile: {label} · {k}K"));
                }
                ui.horizontal_wrapped(|ui| {
                    ui.monospace(id);
                    if ui.small_button("Copy ID").clicked() {
                        ui.ctx().copy_text(id.to_owned());
                        self.status = "Model ID copied".into();
                    }
                });
                ui.separator();
                ui.strong("Context window");
                ui.horizontal_wrapped(|ui| {
                    for k in [32, 64, 128, 256] {
                        if button(ui, &format!("{k}K"), k == self.window) {
                            self.window = k
                        }
                    }
                });
                let tokens = self.window * 1024
                    - if self.window > 32 && self.selected >= 5 {
                        256
                    } else {
                        0
                    };
                muted(ui, format!("{tokens} usable tokens"));
                ui.separator();
                ui.strong("Automatic placement");
                if ready {
                    let b = &self.board;
                    for (label, free, total) in [
                        ("GPU memory", b.total - b.used, b.total),
                        ("System RAM", b.available, b.ram),
                    ] {
                        if total > 0. && free.is_finite() {
                            ui.horizontal_wrapped(|ui| {
                                muted(ui, label);
                                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                    ui.monospace(format!("{free:.1} / {total:.1} GiB free"));
                                });
                            });
                            ui.add(
                                ProgressBar::new((free / total).clamp(0., 1.))
                                    .fill(if label == "System RAM" && free < (ram as f32) {
                                        RED
                                    } else {
                                        GREEN
                                    })
                                    .desired_height(5.),
                            );
                        }
                    }
                    if b.available < ram as f32 {
                        ui.colored_label(
                            RED,
                            format!(
                                "{:.1} GiB short of the {ram} GiB RAM budget before unloading.",
                                ram as f32 - b.available
                            ),
                        );
                    } else {
                        muted(
                            ui,
                            format!(
                                "{ram} GiB host RAM budget. Memory is checked again when loading."
                            ),
                        );
                    }
                }
                let same = self.active() == id
                    && self.data["core"]["window"].as_u64().map_or_else(
                        || self.data["contexts"][id].as_u64() == Some(tokens as u64),
                        |k| k == self.window as u64,
                    );
                if !ready {
                    ui.colored_label(RED, "Service offline. Check Settings.");
                } else if !ok {
                    ui.colored_label(RED, "Verify or install the model in Setup & downloads.");
                } else if same {
                    ui.colored_label(GREEN, "Ready at this context");
                } else if !self.active().is_empty() {
                    muted(
                        ui,
                        format!("Unload {} before switching model or context.", self.name()),
                    );
                }
                ui.add_space(3.);
                ui.add_enabled_ui(
                    !self.busy && ready && ok && (same || self.active().is_empty()),
                    |ui| {
                        let label = if same {
                            "Open chat".into()
                        } else {
                            format!("Load at {}K", self.window)
                        };
                        if ui
                            .add(
                                Button::new(RichText::new(label).strong())
                                    .fill(ACCENT)
                                    .min_size(vec2(ui.available_width(), 42.)),
                            )
                            .clicked()
                        {
                            if same {
                                self.new_chat();
                            } else {
                                let k = self.window;
                                self.job("Loading model…", move |_| load(id, k));
                            }
                        }
                    },
                );
                if folder.is_dir() && ui.link("Open model folder  ↗").clicked() {
                    open(folder);
                }
            });
        });
    }
    fn send(&mut self) {
        self.send_selected(self.active().to_owned(), None)
    }
    pub(super) fn send_selected(&mut self, id: String, autoload: Option<u32>) {
        if self.remote_host.is_some() && (autoload.is_some() || self.active() != id) {
            return;
        }
        if !self.connected || self.busy || id.is_empty() {
            return;
        }
        let standard = self.prefer_standard();
        let chat = &mut self.chats[self.current];
        if !chat.model.is_empty() && chat.model != id {
            return;
        }
        let q = chat.input.trim().to_owned();
        if q.is_empty() {
            return;
        }
        chat.input.clear();
        chat.model = id.clone();
        if self.lab.enabled && !chat.thought.is_empty() && !chat.messages.is_empty() {
            chat.reasoning
                .insert(chat.messages.len() - 1, std::mem::take(&mut chat.thought));
        }
        chat.thought.clear();
        chat.messages.push(json!({"role":"user","content":q}));
        let mut messages = chat.messages.clone();
        if !self.system.trim().is_empty() {
            messages.insert(0, json!({"role":"system","content":self.system}));
        }
        chat.messages.push(json!({"role":"assistant","content":""}));
        self.source = 0;
        let mut body = json!({"model":id,"messages":messages,"stream":true,"temperature":self.temp,"max_tokens":self.tokens});
        if self.lab.enabled && self.effective_temp() > 0. {
            self.lab.sampling.apply(&mut body);
        }
        if self.remote_host.is_none() && staged() && !self.temp_changed {
            body["rf_default_temperature"] = json!(true);
        }
        self.writing = true;
        self.job(
            if autoload.is_some() {
                "Loading and generating…"
            } else {
                "Generating…"
            },
            move |tx| {
                if let Some(k) = autoload {
                    load_profile(&id, k, standard)?;
                }
                let usage = call_watched(
                    "/v1/chat/completions",
                    body,
                    |s, t| {
                        let _ = tx.send(Event::Chunk(s, t));
                    },
                    |socket| {
                        let _ = tx.send(Event::ChatSocket(socket));
                    },
                )?;
                Ok(usage["completion_tokens"]
                    .as_u64()
                    .map_or("Reply complete".into(), |n| {
                        format!("Reply complete   /   {n} tokens")
                    }))
            },
        );
    }
    pub fn chat(&mut self, ui: &mut Ui) {
        let id = self.active().to_owned();
        let model = self.chats[self.current].model.clone();
        let mismatch = !model.is_empty() && model != id;
        ui.horizontal(|ui| {
            title(ui, self.name());
            if !id.is_empty() {
                muted(ui, format!("{} tokens", self.data["contexts"][&id]));
            }
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if ui.toggle_value(&mut self.show_engine, "Engine").clicked() && self.show_engine {
                    self.show_source = false;
                }
                if ui
                    .toggle_value(&mut self.show_source, "Code pane")
                    .clicked()
                    && self.show_source
                {
                    self.show_engine = false;
                }
                if button(ui, "Models", false) {
                    self.page = 1
                }
            });
        });
        if mismatch && self.preview.is_some() {
            muted(ui, "Captured Qwen4 response   /   offline preview")
        } else if mismatch {
            ui.colored_label(
                RED,
                format!("This conversation belongs to {model}. Reload it or start a new chat."),
            );
        }
        let has_code = self.chats[self.current]
            .messages
            .last()
            .and_then(|m| m["content"].as_str())
            .is_some_and(|s| !fences(s).is_empty());
        if self.show_engine && !(self.show_source && has_code) {
            self.engine_panel(ui);
        }
        let chat = &mut self.chats[self.current];
        let reply = chat
            .messages
            .last()
            .and_then(|m| m["content"].as_str())
            .unwrap_or("");
        let blocks = fences(reply);
        if self.show_source && !blocks.is_empty() {
            SidePanel::right("code")
                .resizable(true)
                .default_width(430.)
                .width_range(260.0..=ui.available_width() * 0.6)
                .frame(card())
                .show_inside(ui, |ui| {
                    self.source = self.source.min(blocks.len() - 1);
                    ui.horizontal_wrapped(|ui| {
                        title(ui, "Code");
                        for (i, (lang, _)) in blocks.iter().enumerate() {
                            if ui
                                .selectable_label(i == self.source, format!("{}  {}", i + 1, lang))
                                .clicked()
                            {
                                self.source = i
                            }
                        }
                    });
                    let code = blocks[self.source].1;
                    ui.horizontal(|ui| {
                        if button(ui, "Copy", false) {
                            ui.ctx().copy_text(code.into())
                        }
                        if button(ui, "Save as…", false) {
                            self.status = save(code)
                        }
                    });
                    ui.separator();
                    ScrollArea::both().id_salt("source").show(ui, |ui| {
                        ui.add(Label::new(highlight(code)).selectable(true).extend());
                    });
                });
        }
        let can = self.connected && !id.is_empty() && !mismatch && !self.busy;
        let mut send = false;
        let mut load_chat = None;
        TopBottomPanel::bottom("composer")
            .frame(card())
            .show_inside(ui, |ui| {
                let edit = ui.add(
                    TextEdit::multiline(&mut chat.input)
                        .desired_width(f32::INFINITY)
                        .desired_rows(3)
                        .hint_text(if id.is_empty() {
                            "Load a model to send a message"
                        } else {
                            "Ask a question or paste code…"
                        }),
                );
                ui.horizontal_wrapped(|ui| {
                    if button(ui, "Insert text file", false) {
                        if let Some(p) = file(false) {
                            match fs::metadata(&p) {
                                Ok(m) if m.is_file() && m.len() <= 131072 => {
                                    match fs::read_to_string(p) {
                                        Ok(s) => chat.input += &format!("\n{s}\n"),
                                        Err(e) => self.status = e.to_string(),
                                    }
                                }
                                _ => self.status = "Select a UTF-8 file up to 128 KiB".into(),
                            }
                        }
                    }
                    if ui.available_width() > 260. {
                        muted(ui, "Ctrl + Enter to send");
                    }
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        ui.add_enabled_ui(can && !chat.input.trim().is_empty(), |ui| {
                            send = button(ui, "Send  ↑", true)
                        });
                    });
                });
                send |= can
                    && edit.has_focus()
                    && ui.input(|i| i.modifiers.command && i.key_pressed(Key::Enter));
            });
        ScrollArea::vertical()
            .id_salt(("chat", self.current))
            .stick_to_bottom(true)
            .show(ui, |ui| {
                if chat.messages.is_empty() {
                    ui.add_space(26.);
                    ui.vertical_centered(|ui| {
                        ui.image((self.logo.id(), vec2(58., 55.)));
                        if id.is_empty() {
                            title(ui, "Start a local conversation");
                            let (key, name, ..) = MODELS[self.selected];
                            muted(ui, format!("{name}   /   {}K context", self.window));
                            ui.add_enabled_ui(self.connected && !self.busy, |ui| {
                                if button(ui, "Load model", true) {
                                    load_chat = Some((key, self.window));
                                }
                            });
                            if ui.link("Choose another model").clicked() {
                                self.page = 1;
                            }
                            return;
                        }
                        title(ui, "What would you like to build?");
                        muted(ui, "Conversation history stays in memory for this session.");
                        ui.add_space(10.);
                        for q in [
                            "Review a function for edge cases",
                            "Write a Python command-line tool",
                            "Explain a concept step by step",
                        ] {
                            if button(ui, q, false) {
                                chat.input = format!("{q}: ")
                            }
                        }
                    });
                }
                for (i, m) in chat.messages.iter().enumerate() {
                    let user = m["role"] == "user";
                    let t = text(&m["content"]);
                    card()
                        .fill(if user {
                            Color32::from_rgb(49, 27, 36)
                        } else {
                            PANEL
                        })
                        .show(ui, |ui| {
                            ui.set_min_width(ui.available_width());
                            ui.horizontal(|ui| {
                                ui.colored_label(
                                    if user { RED } else { GREEN },
                                    if user { "You" } else { &chat.model },
                                );
                                if ui.small_button("Copy").clicked() {
                                    ui.ctx().copy_text(t.into())
                                }
                            });
                            if i + 1 == chat.messages.len() && !chat.thought.is_empty() {
                                ui.collapsing("Reasoning", |ui| muted(ui, &chat.thought));
                            }
                            if t.is_empty() {
                                muted(ui, "Generating…")
                            } else if user {
                                ui.add(Label::new(t).selectable(true).wrap());
                            } else {
                                for (j, part) in t.split("```").enumerate() {
                                    if j % 2 == 0 {
                                        if !part.trim().is_empty() {
                                            ui.add(
                                                Label::new(part.trim().replace("**", ""))
                                                    .selectable(true)
                                                    .wrap(),
                                            );
                                        }
                                    } else if self.show_source
                                        && i + 1 == chat.messages.len()
                                        && j / 2 < blocks.len()
                                    {
                                        if ui
                                            .button(format!(
                                                "View {} in code pane   →",
                                                blocks[j / 2].0
                                            ))
                                            .clicked()
                                        {
                                            self.source = j / 2
                                        }
                                    } else {
                                        let (language, body) =
                                            part.split_once('\n').unwrap_or(("", part));
                                        Frame::none()
                                            .fill(BASE)
                                            .rounding(6.)
                                            .inner_margin(12.)
                                            .show(ui, |ui| {
                                                ui.set_min_width(ui.available_width());
                                                ui.horizontal(|ui| {
                                                    muted(
                                                        ui,
                                                        if language.is_empty() {
                                                            "Code"
                                                        } else {
                                                            language
                                                        },
                                                    );
                                                    if ui.small_button("Copy code").clicked() {
                                                        ui.ctx().copy_text(body.into());
                                                        self.status = "Code copied".into();
                                                    }
                                                    if i + 1 == chat.messages.len()
                                                        && j / 2 < blocks.len()
                                                        && ui.small_button("Expand").clicked()
                                                    {
                                                        self.show_engine = false;
                                                        self.show_source = true;
                                                        self.source = j / 2;
                                                    }
                                                });
                                                ui.separator();
                                                ScrollArea::horizontal()
                                                    .id_salt(("snippet", self.current, i, j))
                                                    .show(ui, |ui| {
                                                        ui.add(
                                                            Label::new(highlight(body))
                                                                .selectable(true)
                                                                .extend(),
                                                        );
                                                    });
                                            });
                                    }
                                }
                            }
                        });
                }
            });
        if let Some((key, k)) = load_chat {
            self.job("Loading model…", move |_| load(key, k));
        }
        if send {
            self.send()
        }
    }
    pub fn performance(&mut self, ui: &mut Ui) {
        self.meters(ui);
        card().show(ui,|ui|{
            ui.set_min_width(ui.available_width());
            ui.horizontal(|ui|{
                title(ui,"Profile B   /   Qwen4 35B at 32K");
                if ui.button("Refresh results").clicked(){self.screens=screens()}
            });
            muted(ui,"Decode tok/s · 1,024 tokens per task including reasoning · single launches");
            if let Some(rows)=self.screens.as_array().filter(|rows| !rows.is_empty()){
                let fastest = rows.iter().filter_map(|r| r["combined"].as_f64()).fold(0., f64::max);
                ScrollArea::horizontal().show(ui, |ui| {
                Grid::new("octa").spacing([12.,9.]).striped(true).show(ui,|ui|{
                    for field in ["Configuration","Adventure","SQLite","Pooled","Relative speed","Strict","Peak MiB"]{ui.strong(field);}ui.end_row();
                    for r in rows{
                        let original = text(&r["label"]);
                        ui.label(comparison_label(original));
                        for k in ["adventure","sqlite","combined"] {
                            ui.monospace(r[k].as_f64().map_or("—".into(), |v| format!("{v:.2}")));
                        }
                        let (track, _) = ui.allocate_exact_size(vec2(100., 9.), Sense::hover());
                        ui.painter().rect_filled(track, 2., EDGE);
                        if let Some(rate) = r["combined"].as_f64().filter(|v| *v > 0.) {
                            let size = vec2(track.width() * (rate / fastest) as f32, track.height());
                            ui.painter().rect_filled(Rect::from_min_size(track.min, size), 2., RED);
                        }
                        ui.label(r["strict"].as_u64().map_or("—".into(),|v|format!("{v}/6")));
                        ui.label(r["peak"].as_u64().map_or("—".into(),|v|v.to_string()));ui.end_row();
                    }
                });
                });
                muted(ui,"Bars compare pooled tok/s to the fastest run.");
                muted(ui,"Strict scoring includes output format. A dash means unmeasured. Interrupted runs excluded.");
            }else{muted(ui,"No completed comparison available.")}
        });
        self.graph(ui);
        card().show(ui,|ui|{ui.set_min_width(ui.available_width());
title(ui,"Quick benchmark");
muted(ui,"One fixed prompt · up to 256 tokens · includes prompt processing");
let id=self.active().to_owned();
ui.add_enabled_ui(!id.is_empty()&&self.connected&&!self.busy,|ui|{if button(ui,"Run benchmark",true){self.job("Measuring…",move|_|{let start=Instant::now();
let v=query("/v1/chat/completions",json!({"model":id,"messages":[{"role":"user","content":"Explain the solar system planet by planet in detail."}],"temperature":0,"max_tokens":256}))?;
let n=v["usage"]["completion_tokens"].as_u64().ok_or("Missing token count")?;
Ok(format!("Benchmark: {id}   /   {n} tokens   /   {:.2} tok/s overall",n as f64/start.elapsed().as_secs_f64()))})}});
for line in &self.bench{ui.label(line);
}});
    }
    pub fn activity(&self, ui: &mut Ui) {
        let frame = if ui.visuals().dark_mode {
            card()
        } else {
            Frame::group(ui.style())
        };
        frame.show(ui, |ui| {
            ui.set_min_width(ui.available_width());
            title(ui, "Recent requests");
            muted(
                ui,
                "The service retains up to 60 requests. Prompts and replies are excluded.",
            );
            Grid::new("requests")
                .striped(true)
                .spacing([22., 12.])
                .show(ui, |ui| {
                    for h in ["Time", "Model", "State", "Output", "Throughput", "Elapsed"] {
                        ui.strong(h);
                    }
                    ui.end_row();
                    for r in self.data["rows"].as_array().into_iter().flatten() {
                        for k in ["clock", "model", "state"] {
                            ui.label(text(&r[k]));
                        }
                        ui.label(r["output"].to_string());
                        ui.label(rate(r));
                        ui.label(format!("{:.2} s", r["elapsed"].as_f64().unwrap_or(0.)));
                        ui.end_row();
                    }
                });
        });
        frame.show(ui, |ui| {
            ui.set_min_width(ui.available_width());
            title(ui, "Service events");
            for e in self.data["events"].as_array().into_iter().flatten() {
                ui.monospace(text(e));
            }
        });
    }
    pub(super) fn connect_button(&mut self, ui: &mut Ui) {
        self.panel_button(ui, "RF Connect", false);
    }
    fn panel_button(&mut self, ui: &mut Ui, label: &str, settings: bool) {
        if !button(ui, label, true) {
            return;
        }
        let tx = self.tx.clone();
        std::thread::spawn(move || {
            let launch = || -> service::Result<()> {
                let panel = std::env::var_os("RF_CONNECT_PANEL")
                    .map(std::path::PathBuf::from)
                    .filter(|p| p.is_absolute() && p.is_file())
                    .ok_or("RF Connect is unavailable. Check RF_CONNECT_PANEL.")?;
                if !Command::new("/usr/bin/python3")
                    .arg("-B")
                    .arg(panel)
                    .arg(if settings { "--settings" } else { "--choose" })
                    .env(
                        "RF_CONTROL_BINARY",
                        std::env::var_os("RF_CONTROL_BINARY")
                            .unwrap_or(std::env::current_exe()?.into_os_string()),
                    )
                    .status()?
                    .success()
                {
                    return Err("RF Connect exited with an error.".into());
                }
                Ok(())
            };
            if let Err(e) = launch() {
                let _ = tx.send(Event::PanelError(e.to_string()));
            }
        });
    }
    pub fn connections(&mut self, ui: &mut Ui) {
        let urls: &[(&str, &str)] = if staged() {
            &[("RF Core   /   This computer", "http://127.0.0.1:11440/v1")]
        } else {
            &[
                ("Desktop   /   OpenCode", "http://127.0.0.1:11438/v1"),
                (
                    "Local Server   /   Private HTTPS",
                    "https://192.168.10.9:11439/v1",
                ),
            ]
        };
        for &(name, url) in urls {
            card().show(ui,|ui|{ui.set_min_width(ui.available_width());
title(ui,name);
ui.horizontal(|ui|{ui.monospace(url);
if button(ui,"Copy URL",false){ui.ctx().copy_text(url.to_owned())}});
if url.starts_with("https"){ui.strong(if self.lan {"LAN access on"} else {"LAN access off"});muted(ui,"Active model only · 192.168.10.0/24 · separate agent key and TLS certificate required.");
let lan=self.lan;
ui.add_enabled_ui(!self.busy&&(self.connected||lan),|ui|{if button(ui,if lan{"Stop Local Server"}else if self.confirm{"Confirm LAN access"}else{"Start Local Server"},!lan){if lan||self.confirm{self.confirm=false;
self.job("Updating Local Server…",move|_|{if !Command::new("systemctl").args(["--user",if lan{"stop"}else{"start"},"rf-laptop"]).status()?.success(){return Err("Could not update Local Server".into())}Ok("Local Server updated".into())})}else{self.confirm=true}}if self.confirm&&ui.button("Cancel").clicked(){self.confirm=false}});
}});
        }
        if staged() {
            card().show(ui, |ui| {
                ui.set_min_width(ui.available_width());
                title(ui, "Server");
                muted(
                    ui,
                    "Share this computer on a trusted LAN and manage paired devices.",
                );
                self.panel_button(ui, "Server settings", true);
            });
        }
        if !self.active().is_empty() {
            ui.horizontal(|ui| {
                ui.monospace(self.active());
                if button(ui, "Copy model ID", false) {
                    ui.ctx().copy_text(self.active().into())
                }
            });
        } else if !staged() {
            muted(
                ui,
                "Load a model to make it available to clients on your local network.",
            )
        }
    }
    fn open_workspace(&mut self, workspace: &'static str) {
        let port = self.webui_port;
        let tx = self.tx.clone();
        std::thread::spawn(move || {
            let result = std::env::var_os("RF_APP_START").map(|launcher| {
                Command::new("bash")
                    .arg(launcher)
                    .arg(workspace)
                    .arg(port.to_string())
                    .status()
            });
            let why = match result {
                Some(Ok(status)) if status.success() => return,
                Some(Ok(status)) if workspace == "webui" => match status.code() {
                    Some(3) => "Port in use. Check the Open WebUI port.",
                    Some(4) => "Start Open WebUI locally or install it in ~/.local/share/rf-webui.",
                    _ => "Open WebUI could not start. Check the local installation.",
                },
                _ => "Workspace unavailable. Launch via Radeon Foundry.",
            };
            let _ = tx.send(Event::PanelError(why.into()));
        });
    }
    pub fn settings(&mut self, ui: &mut Ui) {
        if staged() {
            ui.heading("Settings");
            ui.horizontal_wrapped(|ui| {
                self.panel_button(ui, "Change startup mode", false);
                if self.lab.enabled && ui.button("Credits and licenses").clicked() {
                    self.lab.credits = true;
                }
            });
            self.connections(ui);
            card().show(ui, |ui| {
                ui.set_min_width(ui.available_width());
                title(ui,"Open WebUI");
                muted(ui,"Open a local instance in a dedicated window. If offline, start the optional installation in ~/.local/share/rf-webui with RF Core.");
                ui.horizontal_wrapped(|ui|{
                    ui.monospace("127.0.0.1 :");
                    ui.add(DragValue::new(&mut self.webui_port).range(1024..=65535));
                    if button(ui,"Open WebUI",true){self.open_workspace("webui");}
                });
                if self.lab.enabled {ui.collapsing("Other workspaces",|ui|{
                    if ui.button("Open Classic").clicked(){self.open_workspace("rust");}
                    if ui.button("Open Design Lab").clicked(){self.open_workspace("lab");}
                });}
            });
        }
        card().show(ui, |ui| {
            ui.set_min_width(ui.available_width());
            title(ui, "Chat defaults");
            muted(ui, "Applies to new messages until the app closes.");
            let mut temp = self.effective_temp();
            if ui
                .add(Slider::new(&mut temp, 0.0..=1.5).text("Temperature"))
                .changed()
            {
                self.temp = temp;
                self.temp_changed = true;
            }
            ui.add(Slider::new(&mut self.tokens, 128..=8192).text("Reply token limit"));
            if self.lab.enabled {
                ui.horizontal_wrapped(|ui| {
                    for (name, t, p, n) in [
                        ("Precise", 0., None, 2048),
                        ("Balanced", 0.5, Some(0.9), 2048),
                        ("Explore", 0.9, Some(0.95), 4096),
                    ] {
                        if ui.button(name).clicked() {
                            self.temp = t;
                            self.temp_changed = true;
                            self.lab.sampling.top_p = p;
                            self.tokens = n;
                        }
                    }
                });
                self.lab.sampling.controls(ui);
            }
            ui.strong("System instructions");
            ui.add(
                TextEdit::multiline(&mut self.system)
                    .desired_width(f32::INFINITY)
                    .desired_rows(5),
            );
            if self.lab.enabled {
                if ui.checkbox(&mut self.lab.light, "Light theme").changed() {
                    self.lab.palette(ui.ctx());
                }
            } else {
                ui.checkbox(&mut self.show_source, "Show code pane for fenced replies");
            }
            if button(ui, "Reset chat settings", false) {
                self.lab.sampling.top_p = None;
                self.temp = 0.2;
                self.temp_changed = false;
                self.tokens = 2048;
                self.system.clear();
                self.show_source = true
            }
        });
        card().show(ui,|ui|{ui.set_min_width(ui.available_width());
title(ui,"Workstation");
if button(ui, "Upstream credits and licenses", false) {
    open(std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../THIRD_PARTY_NOTICES.md"));
}
muted(ui,"RX 9070 XT   /   0d:00.0    ·    15,850 MiB board limit    ·    100 °C cutoff    ·    15 min idle unload");
ui.horizontal_wrapped(|ui|{if button(ui,"Model files",false){open(home().join("Models"))}if button(ui,"Connection guide",false){open(std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../docs/CONTROL-CENTER.md"))}if !staged()&&!self.connected&&button(ui,"Start service",true){let _=Command::new("systemctl").args(["--user","start","rf-models"]).spawn();
}});
});
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn comparison_preserves_trial_details() {
        assert_eq!(
            comparison_label("Caldera STQ • DFlash2-8"),
            "RF HIP STQ • DFlash2-8"
        );
        for trial in ["E8P12 • repeat", "Fast Mix • MTP-3"] {
            assert_eq!(comparison_label(trial), format!("RF HIP Lattice / {trial}"));
        }
        assert_eq!(
            comparison_label("OctaQuanta • MTP-1"),
            "RF HIP Lattice • MTP-1"
        );
        assert_eq!(comparison_label("Other"), "Other");
    }
    #[test]
    fn code_preserved() {
        let s = "fn main() {\n    let π = 3;\n}\n";
        assert_eq!(highlight(s).text, s);
    }
    #[test]
    fn extracts_code() {
        assert_eq!(
            fences("a```rs\nfn main(){}\n```b```py\npass\n```"),
            [("rs", "fn main(){}\n"), ("py", "pass\n")]
        );
    }
}
