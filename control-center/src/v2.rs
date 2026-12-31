//! Native three-pane workspace. Shares RF Core transport and installer with classic mode.
use super::*;
#[path = "insights.rs"]
mod insights;
#[path = "remote.rs"]
mod remote;
const BG: Color32 = Color32::from_rgb(20, 21, 23);
const SIDE: Color32 = Color32::from_rgb(27, 28, 32);
const LINE: Color32 = Color32::from_rgb(46, 48, 54);
const DIM: Color32 = Color32::from_rgb(151, 165, 186);
const RUBY: Color32 = Color32::from_rgb(220, 28, 53);
const CONSOLE: usize = 9;
const TABS: [&str; 10] = [
    "Chat",
    "Activity",
    "Downloads",
    "Settings",
    "Dashboard",
    "Models",
    "Performance",
    "KV Memory",
    "Local Server",
    "Console",
];
#[derive(Clone, Copy)]
enum Jump {
    History,
    New,
    Model(usize),
    Page(usize),
    Context(u32),
}
#[derive(Default)]
struct Finder {
    models: bool,
    query: String,
    cursor: usize,
}
#[derive(Default)]
pub(super) struct LayoutState {
    pub(super) sampling: workspace::Sampling,
    pub enabled: bool,
    pub socket: Option<std::net::TcpStream>,
    pub stopped: bool,
    tab: usize,
    pub(super) windows: [u32; 7],
    pub(super) standard: [bool; 7],
    initialized: bool,
    pub(super) light: bool,
    hide_left: bool,
    hide_right: bool,
    pub(super) credits: bool,
    finder: Option<Finder>,
    sessions: history::History,
}
impl LayoutState {
    pub fn preview_name(&self) -> &'static str {
        if self.finder.is_some() {
            return "V2-Find";
        }
        [
            "V2-Chat",
            "V2-Activity",
            "V2-Downloads",
            "V2-Settings",
            "V2-Dashboard",
            "V2-Models",
            "V2-Performance",
            "V2-Memory",
            "V2-Server",
            "V2-Console",
        ][self.tab]
    }
    fn panel(&self) -> Color32 {
        if self.light {
            Color32::from_gray(243)
        } else {
            SIDE
        }
    }
    fn bg(&self) -> Color32 {
        if self.light {
            Color32::WHITE
        } else {
            BG
        }
    }
    fn edge(&self) -> Color32 {
        if self.light {
            Color32::from_gray(213)
        } else {
            LINE
        }
    }
    fn dim(&self) -> Color32 {
        if self.light {
            Color32::from_rgb(69, 83, 105)
        } else {
            DIM
        }
    }
    pub(super) fn palette(&self, ctx: &Context) {
        let mut s = (*ctx.style()).clone();
        let mut v = if self.light {
            Visuals::light()
        } else {
            Visuals::dark()
        };
        v.panel_fill = self.panel();
        v.window_fill = self.panel();
        v.extreme_bg_color = self.bg();
        v.widgets.noninteractive.bg_stroke = Stroke::new(1_f32, self.edge());
        v.widgets.inactive.bg_fill = self.edge();
        v.widgets.inactive.weak_bg_fill = self.edge();
        v.widgets.inactive.rounding = 5.0.into();
        v.selection.bg_fill = RUBY;
        v.hyperlink_color = RED;
        v.override_text_color = Some(if self.light {
            Color32::from_gray(32)
        } else {
            Color32::from_gray(235)
        });
        s.visuals = v;
        s.spacing.item_spacing = vec2(8., 7.);
        s.spacing.button_padding = vec2(9., 5.);
        for t in [TextStyle::Body, TextStyle::Button] {
            s.text_styles.insert(t, FontId::proportional(15.));
        }
        ctx.set_style(s);
    }
}
fn caption(ui: &mut Ui, t: impl Into<String>, col: Color32) {
    ui.label(RichText::new(t).size(12.).color(col));
}
fn pair(ui: &mut Ui, key: &str, value: impl ToString) {
    ui.horizontal(|ui| {
        ui.label(key);
        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
            ui.monospace(value.to_string());
        });
    });
}
fn window(d: &Value, id: &str) -> u32 {
    match d["contexts"][id]
        .as_u64()
        .unwrap_or_default()
        .saturating_add(512)
        / 1024
    {
        k @ (32 | 64 | 128 | 256) => k as u32,
        _ => 32,
    }
}
fn primary(label: &str) -> Button<'_> {
    Button::new(RichText::new(label).strong().color(Color32::WHITE))
        .fill(RUBY)
        .rounding(6.)
}
impl Studio {
    pub(super) fn init_lab(&mut self, ctx: &Context) {
        if self.preview.as_deref() == Some("Find") {
            self.lab.finder = Some(Finder::default());
        }
        self.lab.enabled = true;
        self.lab.windows.fill(32);
        self.lab.tab = TABS
            .iter()
            .position(|t| Some(*t) == self.preview.as_deref())
            .unwrap_or(0);
        if self.remote_host.is_none() {
            self.chats.resize_with(MODELS.len(), Chat::default);
        }
        self.lab.palette(ctx);
    }
    pub(super) fn lab_sync(&mut self, d: &Value) {
        if self.lab.initialized {
            return;
        }
        for (i, m) in MODELS.iter().enumerate() {
            self.lab.windows[i] = self
                .downloads
                .as_ref()
                .and_then(|downloads| downloads.saved(m.0))
                .map_or_else(|| window(d, m.0), |(_, k)| k);
            if d["active"] == m.0 {
                self.selected = i;
                self.current = i;
            }
        }
        self.lab.initialized = true;
    }
    fn lab_ready(&self) -> bool {
        self.downloads
            .as_ref()
            .and_then(|d| d.ready(MODELS[self.selected].0))
            == Some(true)
    }
    fn matches_active(&self) -> bool {
        let id = MODELS[self.selected].0;
        self.active() == id && window(&self.data, id) == self.lab.windows[self.selected]
    }
    pub(super) fn coding_limit(&self) -> Option<u64> {
        let id = MODELS[self.selected].0;
        let k = self.lab.windows[self.selected];
        if !self.lab.enabled || !staged() || k != 32 {
            return None;
        }
        self.data["coding_limits"][id].as_u64()
    }
    pub(super) fn prefer_standard(&self) -> bool {
        self.coding_limit().is_some() && self.lab.standard[self.selected]
    }
    pub(super) fn predicts_fallback(&self) -> bool {
        self.active().is_empty()
            && !self.prefer_standard()
            && self
                .coding_limit()
                .is_some_and(|limit| self.board.used * 1024. > limit as f32)
    }
    fn profile_hint(&self) -> &'static str {
        let id = MODELS[self.selected].0;
        let k = self.lab.windows[self.selected];
        if self.active() == id {
            return match self.data["core"]["route"].as_str() {
                Some("RF HIP Direct") => "Direct code",
                Some("RF HIP Rapid") => "Rapid code",
                _ => "Standard",
            };
        }
        if let Some((label, saved_k)) = self.downloads.as_ref().and_then(|d| d.saved(id)) {
            if saved_k == k && !self.prefer_standard() {
                return label;
            }
        }
        if self.predicts_fallback() {
            return "Standard (VRAM fallback)";
        }
        if self.prefer_standard() || self.coding_limit().is_none() {
            return "Standard";
        }
        if id == "qwen4-35b" {
            "Direct code"
        } else {
            "Rapid code"
        }
    }
    fn lab_choose(&mut self, i: usize) {
        if !self.busy {
            self.lab.finder = None;
            self.lab.sessions.open = false;
            self.selected = i;
            self.current = i;
            self.lab.tab = 0;
        }
    }
    fn last_reply(&self, id: &str) -> Option<&Value> {
        self.data["rows"]
            .as_array()?
            .iter()
            .find(|r| r["model"] == id && r["rate"].as_f64().is_some_and(|n| n > 0.))
    }
    fn find_panel(&mut self, ui: &mut Ui) {
        let mut f = self.lab.finder.take().unwrap();
        let dim = self.lab.dim();
        let mut close = false;
        ui.horizontal(|ui| {
            ui.heading(if f.models {
                "Switch model"
            } else {
                "Quick find"
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                close = ui.button("Close  Esc").clicked();
            });
        });
        ui.add_space(10.);
        let key = |k| ui.input_mut(|i| i.consume_key(eg::Modifiers::NONE, k));
        let (escape, enter, up, down) = (
            key(Key::Escape),
            key(Key::Enter),
            key(Key::ArrowUp),
            key(Key::ArrowDown),
        );
        if escape || close {
            return;
        }
        let input = ui.add_sized(
            [ui.available_width(), 36.],
            eg::TextEdit::singleline(&mut f.query).hint_text(if f.models {
                "Search local models"
            } else {
                "Search models, pages or context sizes"
            }),
        );
        input.request_focus();
        if input.changed() {
            f.cursor = 0;
        }
        caption(
            ui,
            "↑ ↓  Navigate     Enter  Select     Ctrl+L  Models     Ctrl+K  All",
            dim,
        );
        let mut items = Vec::new();
        if !self.busy {
            for (i, &(id, name, ..)) in MODELS.iter().enumerate() {
                let state = if self.active() == id {
                    "Loaded"
                } else if self.downloads.as_ref().and_then(|d| d.ready(id)) == Some(false) {
                    "Setup needed"
                } else if !self.chats[i].input.is_empty() {
                    "Draft"
                } else {
                    "Local"
                };
                let recent = self
                    .last_reply(id)
                    .map(|r| format!(" · last {}", rate(r)))
                    .unwrap_or_default();
                items.push((
                    name.to_string(),
                    format!("{state} · {}K{recent}", self.lab.windows[i]),
                    Jump::Model(i),
                ));
            }
        }
        if !f.models {
            items.push(("History".into(), "Ctrl+H".into(), Jump::History));
            if !self.busy {
                items.push(("New chat".into(), "Ctrl+N".into(), Jump::New));
            }
            for (i, t) in TABS.iter().enumerate() {
                items.push((t.to_string(), "Page".into(), Jump::Page(i)));
            }
            if !self.busy && self.active().is_empty() {
                for k in [32, 64, 128, 256] {
                    items.push((
                        format!("Set context to {k}K"),
                        "Selected model".into(),
                        Jump::Context(k),
                    ));
                }
            }
        }
        let query = f.query.to_lowercase();
        items.retain(|(name, info, _)| {
            let s = format!("{name} {info}").to_lowercase();
            query.split_whitespace().all(|word| s.contains(word))
        });
        let n = items.len().max(1);
        f.cursor = (f.cursor + n + down as usize - up as usize) % n;
        let mut action = None;
        ui.add_space(8.);
        caption(
            ui,
            if self.busy {
                "Model selection is paused while a request runs."
            } else {
                "Selecting a model keeps drafts and leaves GPU memory unchanged."
            },
            dim,
        );
        ScrollArea::vertical().id_salt("finder").show(ui, |ui| {
            if items.is_empty() {
                ui.label("No matching results.");
            }
            for (i, (title, hint, target)) in items.iter().enumerate() {
                let selected = f.cursor == i;
                let narrow = ui.available_width() < 440.;
                let (rect, res) = ui.allocate_exact_size(
                    vec2(ui.available_width(), if narrow { 55. } else { 42. }),
                    Sense::click(),
                );
                let pen = ui.painter_at(rect);
                pen.rect_filled(
                    rect,
                    4.,
                    if selected {
                        Color32::from_rgba_unmultiplied(232, 23, 56, 35)
                    } else if res.hovered() {
                        self.lab.edge()
                    } else {
                        self.lab.panel()
                    },
                );
                if selected {
                    pen.rect_filled(
                        Rect::from_min_size(rect.min, vec2(3., rect.height())),
                        0.,
                        RUBY,
                    );
                }
                let left = rect.left_center() + vec2(14., 0.);
                pen.text(
                    left - vec2(0., if narrow { 10. } else { 0. }),
                    Align2::LEFT_CENTER,
                    title,
                    FontId::proportional(14.),
                    ui.visuals().text_color(),
                );
                pen.text(
                    if narrow {
                        left + vec2(0., 11.)
                    } else {
                        rect.right_center() - vec2(14., 0.)
                    },
                    if narrow {
                        Align2::LEFT_CENTER
                    } else {
                        Align2::RIGHT_CENTER
                    },
                    hint,
                    FontId::proportional(12.),
                    dim,
                );
                if selected && (up || down || input.changed()) {
                    res.scroll_to_me(None);
                }
                if res.clicked() || (enter && selected) {
                    action = Some(*target);
                }
            }
        });
        match action {
            Some(Jump::History) => self.toggle_history(),
            Some(Jump::New) => self.lab_new_chat(),
            Some(Jump::Model(i)) => self.lab_choose(i),
            Some(Jump::Page(i)) => {
                self.lab.tab = i;
                self.confirm = false;
            }
            Some(Jump::Context(k)) => {
                self.lab.windows[self.selected] = k;
                self.lab.tab = 0;
            }
            None => self.lab.finder = Some(f),
        }
    }
    fn lab_library(&mut self, ui: &mut Ui) {
        let dim = self.lab.dim();
        pair(ui, "Local models", MODELS.len());
        ui.add_space(5.);
        let height = (ui.available_height() - 155.).max(100.);
        ScrollArea::vertical()
            .id_salt("library")
            .max_height(height)
            .auto_shrink([false, false])
            .show(ui, |ui| {
                for (i, &(id, name, engine, ..)) in MODELS.iter().enumerate() {
                    let selected = i == self.selected;
                    let active = id == self.active();
                    let state = if active {
                        "Loaded".into()
                    } else if self.downloads.as_ref().and_then(|d| d.ready(id)) == Some(false) {
                        "Setup needed".into()
                    } else if !self.chats[i].messages.is_empty() {
                        format!("{} turns", self.chats[i].messages.len() / 2)
                    } else {
                        "Available".into()
                    };
                    let size = vec2(
                        ui.available_width(),
                        if name.len() > 27 && ui.available_width() < 246. {
                            91.
                        } else {
                            75.
                        },
                    );
                    let (rect, res) = ui.allocate_exact_size(size, Sense::click());
                    let p = ui.painter();
                    if selected || res.hovered() {
                        p.rect_filled(
                            rect,
                            6.,
                            if selected {
                                Color32::from_rgba_unmultiplied(232, 23, 56, 32)
                            } else {
                                self.lab.edge()
                            },
                        );
                    }
                    if selected || res.has_focus() {
                        p.rect_stroke(
                            rect,
                            6.,
                            Stroke::new(1_f32, Color32::from_rgba_unmultiplied(232, 23, 56, 135)),
                        );
                    }
                    let mut row = ui.new_child(
                        UiBuilder::new()
                            .max_rect(rect.shrink2(vec2(10., 8.)))
                            .layout(Layout::top_down(Align::Min)),
                    );
                    row.spacing_mut().item_spacing.y = 4.;
                    let name = RichText::new(name).strong().size(13.5);
                    row.add(Label::new(name).selectable(false).sense(Sense::hover()));
                    for text in [
                        engine.to_string(),
                        format!("{}K · {state}", self.lab.windows[i]),
                    ] {
                        row.add(
                            Label::new(RichText::new(text).size(12.).color(if active {
                                GREEN
                            } else {
                                dim
                            }))
                            .selectable(false)
                            .sense(Sense::hover()),
                        );
                    }
                    if res.clicked() {
                        self.lab_choose(i)
                    }
                }
            });
    }
    fn configure_model(&mut self, ui: &mut Ui) {
        let dim = self.lab.dim();
        ui.heading("Model configuration");
        ui.add_space(6.);
        caption(ui, "Model", dim);
        let mut pick = self.selected;
        ui.add_enabled_ui(!self.busy, |ui| {
            ComboBox::from_id_salt("model-chooser")
                .width(ui.available_width())
                .selected_text(MODELS[pick].1)
                .show_ui(ui, |ui| {
                    for (i, m) in MODELS.iter().enumerate() {
                        ui.selectable_value(&mut pick, i, m.1);
                    }
                });
        });
        if pick != self.selected {
            self.lab_choose(pick);
        }
        if let Some(d) = self.downloads.as_mut() {
            d.quick_profile(
                ui,
                MODELS[self.selected].0,
                self.busy || !self.data["active"].as_str().unwrap_or("").is_empty(),
            );
        }
        ui.add_space(4.);
        pair(
            ui,
            "Context window",
            format!("{}K", self.lab.windows[self.selected]),
        );
        ui.add_enabled_ui(!self.busy, |ui| {
            ui.horizontal(|ui| {
                ui.spacing_mut().item_spacing.x = 2.;
                let w = (ui.available_width() - 6.) / 4.;
                for k in [32, 64, 128, 256] {
                    if ui
                        .add_sized(
                            [w, 30.],
                            Button::new(RichText::new(format!("{k}K")).color(
                                if self.lab.windows[self.selected] == k {
                                    ui.visuals().text_color()
                                } else {
                                    dim
                                },
                            ))
                            .fill(if self.lab.windows[self.selected] == k {
                                RUBY.gamma_multiply(0.42)
                            } else {
                                self.lab.bg()
                            })
                            .rounding(5.),
                        )
                        .clicked()
                    {
                        self.lab.windows[self.selected] = k;
                    }
                }
            });
        });
        let w = ui.available_width();
        let idle = self.active().is_empty();
        let ready = self.lab_ready();
        if idle {
            if ui
                .add_enabled(
                    self.connected && !self.busy,
                    primary(if ready {
                        "Load model"
                    } else {
                        "Open downloads"
                    })
                    .min_size(vec2(w, 32.)),
                )
                .clicked()
            {
                if ready {
                    let id = MODELS[self.selected].0;
                    let k = self.lab.windows[self.selected];
                    let standard = self.prefer_standard();
                    self.job("Loading model…", move |_| load_profile(id, k, standard));
                } else {
                    self.lab.tab = 2;
                }
            }
        } else if ui
            .add_enabled(
                !self.busy,
                Button::new("Unload active model").min_size(vec2(w, 32.)),
            )
            .clicked()
        {
            self.job("Unloading…", |_| {
                query("/stop", json!({}))?;
                Ok("Model unloaded".into())
            });
        }
    }
    fn lab_inspector(&mut self, ui: &mut Ui) {
        let b = &self.board;
        let dim = self.lab.dim();
        ui.separator();
        if let Some(limit) = self.coding_limit() {
            let qwen = MODELS[self.selected].0 == "qwen4-35b";
            let active = self.active() == MODELS[self.selected].0;
            let idle = self.active().is_empty();
            ui.strong("32K profile");
            let mut standard = if active {
                !matches!(
                    self.data["core"]["route"].as_str(),
                    Some("RF HIP Direct" | "RF HIP Rapid")
                )
            } else {
                self.prefer_standard()
            };
            ui.add_enabled_ui(idle && !self.busy, |ui| {
                ui.horizontal(|ui| {
                    ui.selectable_value(&mut standard, true, "Standard");
                    ui.selectable_value(
                        &mut standard,
                        false,
                        if qwen { "Direct code" } else { "Rapid code" },
                    );
                });
            });
            if idle {
                self.lab.standard[self.selected] = standard;
            }
            let hint = if standard {
                "General chat, reasoning and images"
            } else if qwen {
                "Text only. Thinking off. Use Standard for math and reasoning."
            } else {
                "Experimental · low reasoning · memory growth observed"
            };
            caption(ui, hint, dim);
            if !idle {
                caption(ui, "Unload to change profile.", dim);
            } else if !standard && self.connected {
                let used = b.used * 1024.;
                if used > limit as f32 {
                    caption(
                        ui,
                        format!("Above {limit} MiB idle limit. Standard fallback."),
                        Color32::from_rgb(219, 130, 44),
                    );
                } else {
                    caption(ui, format!("Idle VRAM: {used:.0} / {limit} MiB"), dim);
                }
            }
            ui.separator();
        }
        ui.spacing_mut().slider_width = ui.available_width() - 6.;
        ui.visuals_mut().widgets.inactive.bg_fill = self.lab.edge();
        ui.visuals_mut().selection.stroke = Stroke::new(1_f32, RUBY);
        let mut temp = self.effective_temp();
        pair(ui, "Temperature", format!("{:.2}", temp));
        if self.temp_changed && ui.small_button("Reset to profile default").clicked() {
            self.temp_changed = false;
            self.temp = 0.2;
        }
        if ui
            .add(
                Slider::new(&mut temp, 0.0..=1.5)
                    .trailing_fill(true)
                    .step_by(0.05)
                    .show_value(false),
            )
            .changed()
        {
            self.temp = temp;
            self.temp_changed = true;
        }
        let mut top = self.lab.sampling.top_p.unwrap_or(1.0);
        pair(
            ui,
            "Top P",
            self.lab
                .sampling
                .top_p
                .map_or("Auto".into(), |v| format!("{v:.2}")),
        );
        if ui
            .add(
                Slider::new(&mut top, 0.05..=1.)
                    .step_by(0.05)
                    .trailing_fill(true)
                    .show_value(false),
            )
            .changed()
        {
            self.lab.sampling.top_p = Some(top);
        }
        pair(ui, "GPU offload", "Auto");
        pair(ui, "Speculation", "Model default");
        ui.separator();
        ui.heading("Live stats");
        let latest = self
            .last_reply(MODELS[self.selected].0)
            .map(rate)
            .unwrap_or_else(|| "— tok/s".into());
        ui.label(RichText::new(latest).size(28.).strong());
        if self.connected {
            pair(ui, "GPU utilization", format!("{:.0}%", b.load));
            pair(ui, "Board power", format!("{:.0} W", b.watts));
        }
    }
    fn lab_chat(&mut self, ui: &mut Ui) {
        ui.horizontal(|ui| {
            if ui
                .small_button("☰")
                .on_hover_text("Toggle navigation · Ctrl+B")
                .clicked()
            {
                self.lab.hide_left ^= true;
            }
            let title = if self.chats[self.current].messages.is_empty() {
                "New chat".to_owned()
            } else {
                self.chats[self.current].title()
            };
            ui.add_sized(
                [(ui.available_width() - 130.).max(80.), 32.],
                Label::new(RichText::new(title).strong().size(17.)).truncate(),
            );
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if ui
                    .button("◫")
                    .on_hover_text("Model configuration · Ctrl+I")
                    .clicked()
                {
                    self.lab.hide_right ^= true;
                }
                if ui.button("</> Code").clicked() {
                    self.chats[self.current].work.open ^= true;
                }
            });
        });
        ui.separator();
        let (id, name, ..) = MODELS[self.selected];
        let k = self.lab.windows[self.selected];
        let idle = self.active().is_empty();
        let ready = self.lab_ready();
        let loaded = self.matches_active();
        let profile = self.profile_hint();
        let can = self.connected && !self.busy && ready && (idle || loaded);
        let msg = if loaded {
            format!("{profile} · {k}K · Ready for a prompt.")
        } else if !ready {
            "Open Downloads to verify or install a model.".into()
        } else if !idle {
            "Unload the active model before switching model or context.".into()
        } else {
            format!("{profile} · {k}K · Loads on your first message.")
        };
        self.chat_panel(ui, id, name, can, idle.then_some(k), &msg);
    }
    fn chat_panel(
        &mut self,
        ui: &mut Ui,
        id: &str,
        name: &str,
        can: bool,
        autoload: Option<u32>,
        msg: &str,
    ) {
        let dim = self.lab.dim();
        let remote = self.remote_host.is_some();
        let mut submit = false;
        let chat = &mut self.chats[self.current];
        if !remote && ui.input_mut(|i| i.consume_key(Modifiers::COMMAND, Key::O)) {
            chat.work.pick();
        }
        if !remote && ui.input_mut(|i| i.consume_key(Modifiers::COMMAND, Key::E)) {
            chat.work.open ^= true;
        }
        if self.preview.as_deref() == Some("Workspace") && !chat.work.open {
            chat.work.review("example.rs","fn average(samples: &[f32]) -> Option<f32> {\n    if samples.is_empty() {\n        return None;\n    }\n    Some(samples.iter().sum::<f32>()\n        / samples.len() as f32)\n}");
        }
        let small = ui.available_width() < 640.;
        chat.work.panel(ui, &mut chat.input, self.busy);
        if small && chat.work.open {
            return;
        }
        TopBottomPanel::bottom("v2-input")
            .frame(
                Frame::none()
                    .fill(self.lab.panel())
                    .inner_margin(12.)
                    .rounding(8.)
                    .stroke(Stroke::new(1_f32, self.lab.edge())),
            )
            .show_inside(ui, |ui| {
                let edit_id = ui.make_persistent_id("prompt");
                if ui.memory(|m| m.has_focus(edit_id)) {
                    submit = ui.input_mut(|i| i.consume_key(Modifiers::NONE, Key::Enter));
                }
                ScrollArea::vertical()
                    .max_height(140.)
                    .id_salt("draft-scroll")
                    .show(ui, |ui| {
                        ui.add(
                            TextEdit::multiline(&mut chat.input)
                                .id(edit_id)
                                .frame(false)
                                .desired_width(f32::INFINITY)
                                .desired_rows(3)
                                .hint_text(if remote {
                                    "Ask the LAN server…"
                                } else {
                                    "Message your model…"
                                }),
                        );
                    });
                ui.horizontal_wrapped(|ui| {
                    if !remote
                        && ui
                            .small_button("Attach file")
                            .on_hover_text("Ctrl+O · Review a text file before inserting it")
                            .clicked()
                    {
                        chat.work.pick();
                    }
                    if !remote
                        && ui
                            .small_button(if chat.work.open {
                                "Hide editor"
                            } else {
                                "Editor"
                            })
                            .on_hover_text("Ctrl+E")
                            .clicked()
                    {
                        chat.work.open ^= true;
                    }
                    if ui.available_width() > 400. {
                        caption(
                            ui,
                            if self.busy {
                                &self.status
                            } else {
                                "Enter to send · Shift + Enter for a new line"
                            },
                            dim,
                        );
                    }
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if self.writing {
                            if ui
                                .add_enabled(self.lab.socket.is_some(), Button::new("■  Stop"))
                                .clicked()
                            {
                                if let Some(s) = self.lab.socket.take() {
                                    self.lab.stopped = true;
                                    let _ = s.shutdown(std::net::Shutdown::Both);
                                }
                            }
                        } else {
                            submit |= ui
                                .add_enabled(
                                    can && !chat.input.trim().is_empty(),
                                    primary("Send  ↑").min_size(vec2(86., 32.)),
                                )
                                .clicked();
                        }
                    });
                });
            });
        ScrollArea::vertical()
            .id_salt(("transcript", id))
            .stick_to_bottom(true)
            .show(ui, |ui| {
                if chat.messages.is_empty() {
                    ui.add_space((ui.available_height() * 0.23).min(146.));
                    ui.vertical_centered(|ui| {
                        ui.label(RichText::new(">_").size(32.).monospace().color(RED));
                        ui.label(
                            RichText::new(format!("Work with {name}"))
                                .size(23.)
                                .strong(),
                        );
                        ui.label(RichText::new(msg).color(dim));
                        ui.add_space(14.);
                        for text in [
                            "Write a Python function with tests",
                            "Explain a GPU memory bottleneck",
                            "Calculate 14 × 8. Reply with only the number.",
                        ] {
                            if ui
                                .add_sized(
                                    [ui.available_width().min(404.), 39.],
                                    Button::new(text)
                                        .fill(self.lab.panel())
                                        .stroke(Stroke::new(1_f32, self.lab.edge()))
                                        .rounding(6.),
                                )
                                .clicked()
                            {
                                chat.input = text.into();
                            }
                        }
                    });
                }
                for (i, m) in chat.messages.iter().enumerate() {
                    ui.push_id(i, |ui| {
                        let answer = m["role"] == "assistant";
                        let body = m["content"].as_str().unwrap_or_default();
                        ui.add_space(10.);
                        if !answer {
                            let max = ui.available_width() * 0.84;
                            ui.with_layout(Layout::top_down(Align::Max), |ui| {
                                let bubble = if self.lab.light {
                                    Color32::from_gray(232)
                                } else {
                                    Color32::from_rgb(40, 43, 49)
                                };
                                Frame::none()
                                    .fill(bubble)
                                    .rounding(13.)
                                    .inner_margin(14.)
                                    .show(ui, |ui| {
                                        ui.set_max_width(max);
                                        ui.add(Label::new(RichText::new(body).size(16.)).wrap());
                                    });
                                ui.horizontal(|ui| {
                                    if ui.small_button("Copy").clicked() {
                                        ui.ctx().copy_text(body.into());
                                    }
                                    if !remote && ui.small_button("Edit").clicked() {
                                        chat.work.review("Message", body);
                                    }
                                });
                            });
                            return;
                        }
                        ui.horizontal(|ui| {
                            ui.image((self.logo.id(), vec2(22., 21.)));
                            ui.strong(name);
                            if !remote {
                                caption(
                                    ui,
                                    format!("{}K context", self.lab.windows[self.selected]),
                                    dim,
                                );
                            }
                            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                if ui.small_button("Copy").clicked() {
                                    ui.ctx().copy_text(body.into());
                                }
                                if !remote && ui.small_button("Edit").clicked() {
                                    chat.work.review("Message", body);
                                }
                            });
                        });
                        let thought =
                            chat.reasoning
                                .get(&i)
                                .map(String::as_str)
                                .unwrap_or_else(|| {
                                    if i + 1 == chat.messages.len() {
                                        &chat.thought
                                    } else {
                                        ""
                                    }
                                });
                        if answer && !thought.is_empty() {
                            ui.collapsing(
                                format!("Reasoning · {} characters", thought.chars().count()),
                                |ui| {
                                    ui.label(thought);
                                },
                            );
                        }
                        for (n, s) in body.split("```").enumerate() {
                            if n % 2 == 0 {
                                ui.label(s.trim());
                            } else {
                                let (lang, code) = s.split_once('\n').unwrap_or(("", s));
                                Frame::none()
                                    .fill(if self.lab.light {
                                        Color32::from_gray(246)
                                    } else {
                                        Color32::from_rgb(14, 15, 17)
                                    })
                                    .stroke(Stroke::new(1_f32, self.lab.edge()))
                                    .rounding(9.)
                                    .inner_margin(13.)
                                    .show(ui, |ui| {
                                        ui.set_min_width(ui.available_width());
                                        ui.horizontal(|ui| {
                                            ui.strong(lang);
                                            if ui.small_button("Copy code").clicked() {
                                                ui.ctx().copy_text(code.into());
                                            }
                                            if !remote && ui.small_button("Edit code").clicked() {
                                                chat.work.review(lang, code);
                                            }
                                        });
                                        ui.separator();
                                        if self.lab.light {
                                            ui.monospace(code);
                                        } else {
                                            ui.label(views::highlight(code));
                                        }
                                    });
                            }
                        }
                        ui.add_space(8.);
                    });
                }
            });
        if submit && can {
            self.send_selected(id.to_string(), autoload);
        }
    }
    fn lab_new_chat(&mut self) {
        if !self.busy {
            self.lab
                .sessions
                .archive(self.current, &mut self.chats[self.current]);
            self.lab_choose(self.current);
        }
    }
    fn toggle_history(&mut self) {
        self.lab.finder = None;
        self.lab.sessions.toggle();
    }
    pub(super) fn lab_screen(&mut self, ctx: &Context) {
        let cmd = |key| ctx.input(|i| i.modifiers.command && i.key_pressed(key));
        if cmd(Key::H) {
            self.toggle_history();
        }
        if cmd(Key::N) {
            self.lab_new_chat();
        }
        if cmd(Key::K) || cmd(Key::L) {
            self.lab.sessions.open = false;
            self.lab.finder = Some(Finder {
                models: cmd(Key::L),
                ..Default::default()
            });
        }
        if cmd(Key::B) {
            self.lab.hide_left ^= true;
        }
        if cmd(Key::I) {
            self.lab.hide_right ^= true;
        }
        let dim = self.lab.dim();
        let edge = self.lab.edge();
        let fill = self.lab.panel();
        TopBottomPanel::top("v2-header")
            .frame(
                Frame::none()
                    .fill(fill)
                    .inner_margin(Margin::symmetric(14., 0.)),
            )
            .show(ctx, |ui| {
                ui.horizontal(|ui| {
                    ui.set_height(43.);
                    ui.image((self.logo.id(), vec2(19., 18.)));
                    ui.strong("Radeon Foundry");
                    ui.colored_label(dim, "Control Center");
                    if self.lab.hide_left && ui.button("☰ Menu").clicked() {
                        self.lab.hide_left = false;
                    }
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if self.connected {
                            ui.add(
                                ProgressBar::new(self.board.used / self.board.total.max(1.))
                                    .desired_width(98.)
                                    .desired_height(6.)
                                    .fill(RUBY),
                            );
                            ui.label(format!(
                                "VRAM   {:.1} / {:.0} GiB",
                                self.board.used, self.board.total
                            ));
                            ui.separator();
                            ui.label(format!("{:.0} °C", self.board.temps[0]));
                            ui.separator();
                            ui.label("RX 9070 XT");
                        } else {
                            ui.colored_label(dim, "Waiting for RF Core…");
                        }
                    });
                });
            });
        TopBottomPanel::bottom("v2-footer")
            .frame(
                Frame::none()
                    .fill(fill)
                    .inner_margin(Margin::symmetric(16., 6.)),
            )
            .show(ctx, |ui| {
                ui.horizontal(|ui| {
                    ui.colored_label(
                        if self.connected { GREEN } else { RED },
                        if self.connected {
                            "●  RF Core connected"
                        } else {
                            "●  Offline"
                        },
                    );
                    ui.separator();
                    ui.colored_label(
                        dim,
                        if staged() {
                            "Local server   127.0.0.1:11440"
                        } else {
                            "Local server   127.0.0.1:11438"
                        },
                    );
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        ui.label(format!("{}K context", self.lab.windows[self.selected]));
                        ui.separator();
                        ui.add(
                            Label::new(RichText::new(&self.status).color(
                                if self.status.starts_with("Failed") {
                                    RED
                                } else {
                                    dim
                                },
                            ))
                            .truncate(),
                        )
                        .on_hover_text(&self.status);
                    });
                });
            });
        if !self.lab.hide_left {
            SidePanel::left("v2-library")
                .default_width(232.)
                .width_range(193.0..=305.)
                .frame(Frame::none().fill(fill).inner_margin(14.))
                .show(ctx, |ui| {
                    let w = ui.available_width();
                    if ui
                        .add_enabled(!self.busy, primary("＋    New chat").min_size(vec2(w, 39.)))
                        .clicked()
                    {
                        self.lab_new_chat();
                    }
                    ui.add_space(7.);
                    for i in [4, 0, CONSOLE, 5, 2, 6, 7, 8, 1, 3] {
                        let selected = self.lab.tab == i
                            && !self.lab.sessions.open
                            && self.lab.finder.is_none();
                        let (r, response) = ui.allocate_exact_size(
                            vec2(
                                w,
                                if ctx.screen_rect().height() < 750. {
                                    30.
                                } else {
                                    36.
                                },
                            ),
                            Sense::click(),
                        );
                        let p = ui.painter();
                        if selected || response.hovered() || response.has_focus() {
                            p.rect_filled(
                                r,
                                6.,
                                if selected {
                                    Color32::from_rgba_unmultiplied(220, 28, 53, 34)
                                } else {
                                    edge
                                },
                            );
                        }
                        if selected {
                            p.vline(r.left() + 1., r.y_range(), Stroke::new(3_f32, RUBY));
                        }
                        nav_symbol(
                            p,
                            pos2(r.left() + 21., r.center().y),
                            i,
                            if selected {
                                RED
                            } else {
                                ui.visuals().text_color()
                            },
                        );
                        p.text(
                            pos2(r.left() + 42., r.center().y),
                            Align2::LEFT_CENTER,
                            TABS[i],
                            FontId::proportional(15.),
                            ui.visuals().text_color(),
                        );
                        if response.clicked() {
                            self.lab.tab = i;
                            self.lab.finder = None;
                            self.lab.sessions.open = false;
                            self.confirm = false;
                        }
                    }
                    ui.separator();
                    ui.horizontal(|ui| {
                        if ui.button("Chat history").on_hover_text("Ctrl+H").clicked() {
                            self.toggle_history();
                        }
                        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                            if ui.small_button("Find").on_hover_text("Ctrl+K").clicked() {
                                self.lab.sessions.open = false;
                                self.lab.finder = Some(Finder::default());
                            }
                        });
                    });
                    ScrollArea::vertical().id_salt("recent").show(ui, |ui| {
                        let mut pick = None;
                        for (i, c) in self
                            .chats
                            .iter()
                            .enumerate()
                            .filter(|(_, c)| !c.messages.is_empty() || !c.input.is_empty())
                        {
                            if ui
                                .add_sized(
                                    [w, 29.],
                                    Button::new(c.title()).truncate().frame(i == self.current),
                                )
                                .clicked()
                            {
                                pick = Some(i);
                            }
                        }
                        if let Some(i) = pick {
                            self.lab_choose(i);
                        }
                        if let Some(i) = self.lab.sessions.recent(ui, &mut self.chats, self.busy) {
                            self.lab_choose(i);
                        }
                    });
                });
        }
        if self.lab.tab == CONSOLE && !self.lab.sessions.open && self.lab.finder.is_none() {
            // Console owns its central panel. Keep the workspace sidebar, draft and stream alive.
            self.page = 7;
            self.console(ctx);
            self.lab.tab = match self.page {
                0 => 4,
                1 => 5,
                2 => 0,
                3 => 6,
                4 => 1,
                5 => 8,
                6 => 3,
                8 => 7,
                _ => CONSOLE,
            };
            return;
        }
        if !self.lab.hide_right
            && self.lab.tab == 0
            && !self.lab.sessions.open
            && self.lab.finder.is_none()
        {
            SidePanel::right("v2-metrics")
                .default_width(303.)
                .width_range(250.0..=370.)
                .frame(Frame::none().fill(fill).inner_margin(16.))
                .show(ctx, |ui| {
                    ScrollArea::vertical().show(ui, |ui| {
                        self.configure_model(ui);
                        self.lab_inspector(ui);
                        self.insights(ui);
                    });
                });
        }
        CentralPanel::default()
            .frame(
                Frame::none()
                    .fill(self.lab.bg())
                    .inner_margin(16.)
                    .stroke(Stroke::new(1_f32, edge)),
            )
            .show(ctx, |ui| match self.lab.tab {
                _ if self.lab.sessions.open => {
                    if let Some(model) =
                        self.lab
                            .sessions
                            .panel(ui, &mut self.chats, self.current, self.busy)
                    {
                        self.lab_choose(model);
                    }
                }
                _ if self.lab.finder.is_some() => self.find_panel(ui),
                0 => self.lab_chat(ui),
                4 => {
                    self.page = 0;
                    ScrollArea::vertical().show(ui, |ui| {
                        ui.heading("Dashboard");
                        self.overview(ui);
                    });
                    if self.page == 1 {
                        self.lab.tab = 5;
                    } else if self.page == 2 {
                        self.lab.tab = 0;
                    }
                }
                5 => {
                    ui.heading("Models");
                    self.lab_library(ui);
                }
                6 => {
                    ScrollArea::vertical().show(ui, |ui| {
                        ui.heading("Performance");
                        self.performance(ui);
                    });
                }
                7 => {
                    ScrollArea::vertical().show(ui, |ui| {
                        ui.heading("KV Memory");
                        self.kv_memory(ui);
                    });
                }
                8 => {
                    ScrollArea::vertical().show(ui, |ui| {
                        ui.heading("Local Server");
                        self.connections(ui);
                    });
                }
                1 => {
                    ScrollArea::both().show(ui, |ui| self.activity(ui));
                }
                3 => {
                    ScrollArea::vertical()
                        .id_salt("settings")
                        .show(ui, |ui| self.settings(ui));
                }
                _ => {
                    ScrollArea::vertical().show(ui, |ui| {
                        if let Some(d) = self.downloads.as_mut() {
                            d.show(ui);
                        }
                    });
                }
            });
        Window::new("Credits and licenses")
            .open(&mut self.lab.credits)
            .show(ctx, |ui| {
                let doc = include_str!("../../THIRD_PARTY_NOTICES.md");
                for line in doc.lines().filter(|l| l.starts_with("| RF ")) {
                    let cols: Vec<_> = line.split('|').collect();
                    if cols.len() > 3 {
                        ui.label(format!("{} · {}", cols[1].trim(), cols[3].trim()));
                    }
                }
                if ui.button("Copy full notices").clicked() {
                    ui.ctx().copy_text(doc.into());
                }
            });
    }
}
fn nav_symbol(p: &Painter, center: Pos2, index: usize, color: Color32) {
    let stroke = Stroke::new(1.3_f32, color);
    let line = |points: &[(i8, i8)]| {
        p.add(Shape::line(
            points
                .iter()
                .map(|&(x, y)| center + vec2(x as f32, y as f32))
                .collect(),
            stroke,
        ));
    };
    let rect = |x, y, w, h| {
        p.rect_stroke(
            Rect::from_center_size(center + vec2(x, y), vec2(w, h)),
            1.,
            stroke,
        );
    };
    match index {
        0 => line(&[(-7, -6), (7, -6), (7, 4), (-3, 4), (-7, 7), (-7, -6)]),
        1 => line(&[(-8, 0), (-4, 0), (-2, -7), (2, 7), (4, 0), (8, 0)]),
        2 => {
            line(&[(0, -7), (0, 3)]);
            line(&[(-4, -1), (0, 3), (4, -1)]);
            line(&[(-7, 3), (-7, 7), (7, 7), (7, 3)]);
        }
        3 => {
            p.text(
                center,
                Align2::CENTER_CENTER,
                "⚙",
                FontId::proportional(20.),
                color,
            );
        }
        4 => {
            for x in [-4., 4.] {
                for y in [-4., 4.] {
                    rect(x, y, 6., 6.);
                }
            }
        }
        5 => {
            line(&[(0, -8), (7, -4), (7, 4), (0, 8), (-7, 4), (-7, -4), (0, -8)]);
            line(&[(-7, -4), (0, 0), (7, -4)]);
            line(&[(0, 0), (0, 8)]);
        }
        6 => {
            line(&[(-7, -7), (-7, 7), (7, 7)]);
            line(&[(-5, 2), (0, -3), (3, 0), (8, -6)]);
        }
        CONSOLE => {
            rect(0., 0., 16., 13.);
            line(&[(-5, -3), (-2, 0), (-5, 3)]);
            line(&[(0, 3), (5, 3)]);
        }
        7 => {
            rect(0., 0., 16., 10.);
            for x in [-4, 0, 4] {
                line(&[(x, -2), (x, 2)]);
                line(&[(x, 5), (x, 7)]);
            }
        }
        _ => {
            for y in [-4., 4.] {
                rect(0., y, 15., 5.);
                p.circle_filled(center + vec2(-4., y), 1., color);
            }
        }
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn keyboard_switch_does_not_load_or_erase_drafts() {
        let ctx = Context::default();
        let mut app = Studio::new(&ctx);
        app.init_lab(&ctx);
        app.chats[0].input = "unfinished".into();
        let frame = |a: &mut Studio, key, command| {
            let modifiers = eg::Modifiers {
                command,
                ctrl: command,
                ..Default::default()
            };
            let events = vec![eg::Event::Key {
                key,
                physical_key: None,
                pressed: true,
                repeat: false,
                modifiers,
            }];
            let _ = ctx.run(
                RawInput {
                    modifiers,
                    events,
                    screen_rect: Some(Rect::from_min_size(Pos2::ZERO, vec2(1420., 880.))),
                    ..Default::default()
                },
                |ctx| a.lab_screen(ctx),
            );
        };
        frame(&mut app, Key::L, true);
        assert!(app.lab.finder.as_ref().unwrap().models);
        frame(&mut app, Key::ArrowDown, false);
        frame(&mut app, Key::Enter, false);
        assert_eq!(app.selected, 1);
        app.data["rows"] =
            json!([{"model":"qwen4-35b","rate":213.5},{"model":"inkling-2-mini","rate":181.3}]);
        assert_eq!(
            app.last_reply(MODELS[app.selected].0).unwrap()["rate"],
            181.3
        );
        assert!(app.last_reply("unused").is_none());
        assert_eq!(app.chats[0].input, "unfinished");
        assert!(!app.busy && app.active().is_empty());
        frame(&mut app, Key::K, true);
        app.lab.finder.as_mut().unwrap().query = "128k".into();
        frame(&mut app, Key::Enter, false);
        assert_eq!(app.lab.windows[1], 128);
        frame(&mut app, Key::L, true);
        frame(&mut app, Key::Escape, false);
        assert!(app.lab.finder.is_none());
        app.chats[1].input = "another draft".into();
        app.busy = true;
        frame(&mut app, Key::N, true);
        assert_eq!(app.chats[1].input, "another draft");
        app.busy = false;
        frame(&mut app, Key::N, true);
        assert!(app.chats[1].input.is_empty());
        frame(&mut app, Key::H, true);
        assert!(app.lab.sessions.open);
        let _ = ctx.run(
            RawInput {
                events: vec![eg::Event::Text("ANOTHER".into())],
                ..Default::default()
            },
            |ctx| app.lab_screen(ctx),
        );
        frame(&mut app, Key::Enter, false);
        assert!(!app.lab.sessions.open);
        assert_eq!(app.chats[1].input, "another draft");
        assert_eq!(app.chats[0].input, "unfinished");
    }
    #[test]
    fn coding_is_per_model_and_respects_actual_fallback() {
        if !staged() {
            return;
        }
        let ctx = Context::default();
        let mut a = Studio::new(&ctx);
        a.init_lab(&ctx);
        a.data = json!({"coding_limits":{"qwen4-35b":800,"muse-glimmer-30b":850}});
        a.lab.windows[0] = 32;
        assert_eq!(a.coding_limit(), Some(800));
        a.board.used = 801. / 1024.;
        assert_eq!(a.profile_hint(), "Standard (VRAM fallback)");
        assert_eq!(a.effective_temp(), 0.2);
        a.board.used = 800. / 1024.;
        assert_eq!(a.profile_hint(), "Direct code");
        assert_eq!(a.effective_temp(), 0.0);
        a.lab.standard[0] = true;
        assert!(a.prefer_standard());
        assert_eq!(a.effective_temp(), 0.2);
        a.lab.windows[0] = 64;
        assert_eq!(a.coding_limit(), None);
        assert!(!a.prefer_standard());
        a.lab.windows[0] = 32;
        a.lab.standard[0] = false;
        a.data["active"] = json!("qwen4-35b");
        a.data["core"] = json!({"route":"desktop"});
        assert_eq!(a.effective_temp(), 0.2);
        a.data["core"]["route"] = json!("RF HIP Direct");
        a.board.used = 15.;
        assert_eq!(a.profile_hint(), "Direct code");
        assert_eq!(a.effective_temp(), 0.0);
    }
    #[test]
    fn real_controls_switch_tabs_and_preserve_model_drafts() {
        let ctx = Context::default();
        let mut studio = Studio::new(&ctx);
        studio.init_lab(&ctx);
        studio.chats[0].input = "draft".into();
        let frame = |app: &mut Studio, events| {
            let _ = ctx.run(
                RawInput {
                    screen_rect: Some(Rect::from_min_size(Pos2::ZERO, vec2(1420., 880.))),
                    events,
                    ..Default::default()
                },
                |ctx| app.lab_screen(ctx),
            );
        };
        frame(&mut studio, vec![]);
        let click = |app: &mut Studio, x, y| {
            let pos = pos2(x, y);
            for pressed in [true, false] {
                frame(
                    app,
                    vec![
                        eg::Event::PointerMoved(pos),
                        eg::Event::PointerButton {
                            pos,
                            button: PointerButton::Primary,
                            pressed,
                            modifiers: Modifiers::NONE,
                        },
                    ],
                );
            }
        };
        assert_eq!(studio.lab.tab, 0);
        studio.busy = true;
        click(&mut studio, 100., 211.);
        assert_eq!(studio.lab.tab, CONSOLE);
        assert_eq!(studio.lab.preview_name(), "V2-Console");
        frame(&mut studio, vec![]);
        click(&mut studio, 100., 168.);
        assert_eq!(studio.lab.tab, 0);
        assert!(studio.busy);
        assert_eq!(studio.chats[0].input, "draft");
        studio.busy = false;
        click(&mut studio, 100., 513.);
        assert_eq!(studio.lab.tab, 3);
        click(&mut studio, 100., 298.);
        assert_eq!(studio.lab.tab, 2);
        click(&mut studio, 100., 254.);
        assert_eq!(studio.lab.tab, 5);
        frame(&mut studio, vec![]);
        click(&mut studio, 320., 216.);
        assert_eq!((studio.lab.tab, studio.current), (0, 1));
        studio.lab.windows[1] = 128;
        studio.lab_choose(0);
        assert_eq!(studio.chats[0].input, "draft");
        assert_eq!(studio.lab.windows[0], 32);
    }
    #[test]
    fn context_rounding() {
        for n in [32, 64, 128, 256] {
            assert_eq!(window(&json!({"contexts":{"a":n*1024-256}}), "a"), n);
        }
        assert_eq!(window(&Value::Null, "a"), 32);
    }
}
