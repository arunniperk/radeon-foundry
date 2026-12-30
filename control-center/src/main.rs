mod console;
mod downloads;
mod history;
mod memory;
mod service;
mod v2;
mod views;
mod workspace;
use eframe::egui::{self as eg, *};
use serde_json::{json, Value};
use service::*;
use std::{
    collections::VecDeque,
    fs,
    process::Command,
    sync::mpsc::{self, Receiver, Sender},
    time::{Duration, Instant},
};
const RED: Color32 = Color32::from_rgb(255, 57, 88);
const ACCENT: Color32 = Color32::from_rgb(202, 16, 53);
const BASE: Color32 = Color32::from_rgb(15, 16, 20);
const PANEL: Color32 = Color32::from_rgb(28, 30, 37);
const EDGE: Color32 = Color32::from_rgb(52, 55, 65);
const MUTED: Color32 = Color32::from_rgb(165, 174, 194);
const GREEN: Color32 = Color32::from_rgb(94, 220, 163);
const NAV: [&str; 9] = [
    "Overview",
    "Models",
    "Chat",
    "Performance",
    "Activity",
    "Connections",
    "Settings",
    "Console",
    "RF Memory",
];
// Service ID, display name, runtime, local model directory, host admission (GiB), format details.
const MODELS: [(&str, &str, &str, &str, u32, &str); 7] = [
    (
        "qwen4-35b",
        "Qwen4 35B A3B",
        "RF HIP STQ",
        "Qwen4-35B",
        18,
        "DFlash2",
    ),
    (
        "inkling-2-mini",
        "Inkling 2 Mini",
        "RF HIP DSpark",
        "Inkling-2-Mini",
        18,
        "IQ3 · DSpark-6",
    ),
    (
        "gemma4-26b",
        "Gemma 4 26B A4B",
        "RF HIP Accelerated",
        "Gemma-4-26B",
        18,
        "QAT · Q8 KV",
    ),
    (
        "nemotron-cascade-3-30b",
        "Nemotron Labs Cascade-3 30B A3B",
        "RF HIP Standard",
        "Nemotron-Cascade-3-30B-A3B",
        22,
        "IQ4_XS · Q8 KV",
    ),
    (
        "qwen38-122b",
        "Qwen3.8 Flash Next 122B",
        "RF HIP Hybrid",
        "Qwen3.8-Flash-Next-122B",
        50,
        "IQ2_XS · MTP",
    ),
    (
        "muse-glimmer-30b",
        "Muse Glimmer 1.5 30B",
        "RF HIP Vector",
        "Muse-Glimmer-1.5-30B",
        22,
        "DFlash2-15",
    ),
    (
        "mistral5-nano-95b",
        "Mistral 5 Nano 95B",
        "RF HIP Vector",
        "Mistral-5-Nano-95B",
        42,
        "Q4 KV",
    ),
];
fn muted(ui: &mut Ui, s: impl Into<String>) {
    ui.label(
        RichText::new(s)
            .color(if ui.visuals().dark_mode {
                MUTED
            } else {
                Color32::from_gray(78)
            })
            .size(14.),
    );
}
fn title(ui: &mut Ui, s: &str) {
    ui.label(RichText::new(s).strong().size(19.));
}
fn card() -> Frame {
    Frame::none()
        .inner_margin(18.)
        .rounding(10.)
        .stroke(Stroke::new(1_f32, EDGE))
        .fill(PANEL)
}
fn button(ui: &mut Ui, name: &str, primary: bool) -> bool {
    ui.add(
        Button::new(RichText::new(name).strong().color(Color32::WHITE))
            .min_size(vec2(0., 36.))
            .fill(if primary { ACCENT } else { EDGE }),
    )
    .clicked()
}
fn open(p: impl AsRef<std::ffi::OsStr>) {
    let _ = Command::new("xdg-open").arg(p).spawn();
}
#[derive(Default)]
struct Chat {
    work: workspace::Pane,
    session: history::Session,
    reasoning: std::collections::BTreeMap<usize, String>,
    model: String,
    messages: Vec<Value>,
    thought: String,
    input: String,
}
struct Studio {
    remote_host: Option<String>,
    relay_error: Option<String>,
    lab: v2::LayoutState,
    downloads: Option<downloads::Downloads>,
    webui_port: u16,
    show_downloads: bool,
    tab: usize,
    kv_budget: u32,
    experts: Option<(u64, u64)>,
    page: usize,
    selected: usize,
    window: u32,
    search: String,
    tx: Sender<Event>,
    rx: Receiver<Event>,
    connected: bool,
    lan: bool,
    confirm: bool,
    busy: bool,
    writing: bool,
    status: String,
    board: Board,
    data: Value,
    history: VecDeque<f32>,
    chats: Vec<Chat>,
    current: usize,
    source: usize,
    tokens: u32,
    temp: f32,
    temp_changed: bool,
    system: String,
    show_source: bool,
    show_engine: bool,
    gpu: TextureHandle,
    logo: TextureHandle,
    bench: Vec<String>,
    screens: Value,
    preview: Option<String>,
    frames: usize,
}
impl Studio {
    fn new(ctx: &Context) -> Self {
        let mut fonts = FontDefinitions::default();
        if let Ok(bytes) = fs::read("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf") {
            fonts
                .font_data
                .insert("symbols".into(), FontData::from_owned(bytes));
            fonts
                .families
                .get_mut(&FontFamily::Proportional)
                .unwrap()
                .push("symbols".into());
            ctx.set_fonts(fonts);
        }
        let mut style = (*ctx.style()).clone();
        style.visuals = Visuals::dark();
        let v = &mut style.visuals;
        v.override_text_color = Some(Color32::from_gray(241));
        v.panel_fill = BASE;
        v.extreme_bg_color = Color32::from_gray(16);
        v.selection.bg_fill = ACCENT;
        v.hyperlink_color = RED;
        v.widgets.inactive.bg_fill = EDGE;
        v.widgets.hovered.bg_fill = Color32::from_rgb(68, 52, 62);
        v.widgets.hovered.bg_stroke = Stroke::new(1_f32, RED);
        for w in [
            &mut v.widgets.inactive,
            &mut v.widgets.active,
            &mut v.widgets.hovered,
        ] {
            w.rounding = 6.0.into()
        }
        style.spacing.item_spacing = vec2(10., 10.);
        style.spacing.button_padding = vec2(14., 7.);
        style
            .text_styles
            .insert(TextStyle::Body, FontId::proportional(16.));
        style
            .text_styles
            .insert(TextStyle::Button, FontId::proportional(15.));
        ctx.set_style(style);
        let tex = |name, size, data: &[u8]| {
            ctx.load_texture(
                name,
                ColorImage::from_rgba_unmultiplied(size, data),
                TextureOptions::LINEAR,
            )
        };
        let (tx, rx) = mpsc::channel();
        if !cfg!(test) {
            observe(tx.clone());
        }
        let remote = remote();
        let preview = if remote {
            None
        } else {
            std::env::var("RF_PREVIEW").ok()
        };
        let downloads = (!remote && staged()).then(downloads::Downloads::default);
        let show_downloads =
            downloads.is_some() && matches!(preview.as_deref(), None | Some("Models"));
        let page = NAV
            .iter()
            .position(|n| {
                Some(*n) == preview.as_deref()
                    || (*n == "RF Memory" && preview.as_deref() == Some("KV memory"))
            })
            .unwrap_or(if show_downloads { 1 } else { 7 });
        let mut app = Self {
            remote_host: remote
                .then(|| std::env::var("RF_REMOTE_HOST").unwrap_or_else(|_| "LAN server".into())),
            relay_error: None,
            lab: v2::LayoutState::default(),
            downloads,
            webui_port: 3000,
            show_downloads,
            tab: 0,
            kv_budget: 4096,
            experts: None,
            page,
            selected: 0,
            window: 32,
            search: String::new(),
            tx,
            rx,
            connected: false,
            lan: false,
            confirm: false,
            busy: false,
            writing: false,
            status: if remote {
                "Connecting to LAN server…"
            } else {
                "Connecting to local service…"
            }
            .into(),
            board: Board::default(),
            data: Value::Null,
            history: VecDeque::new(),
            chats: vec![Chat::default()],
            current: 0,
            source: 0,
            tokens: 2048,
            temp: 0.2,
            temp_changed: false,
            system: String::new(),
            show_source: false,
            show_engine: true,
            gpu: tex("gpu", [410, 290], include_bytes!("card.rgba")),
            logo: tex("logo", [80, 76], include_bytes!("mark.rgba")),
            bench: vec![],
            screens: if remote {
                Value::Null
            } else {
                views::screens()
            },
            preview,
            frames: 0,
        };
        if app.preview.as_deref() == Some("Chat") {
            if let Some(turn) = std::env::var_os("RF_CAPTURE")
                .and_then(|p| fs::read(p).ok())
                .and_then(|s| serde_json::from_slice::<Value>(&s).ok())
            {
                app.chats[0] = Chat {
                    model: turn[2]["active"].as_str().unwrap_or_default().to_owned(),
                    messages: vec![
                        json!({"role":"user","content":turn[0]}),
                        json!({"role":"assistant","content":turn[1]}),
                    ],
                    ..Default::default()
                };
            }
        }
        if remote || std::env::args().any(|s| s == "--v2") {
            app.init_lab(ctx);
        }
        app
    }
    fn active(&self) -> &str {
        self.data["active"].as_str().unwrap_or("")
    }
    fn core_line(&self, ui: &mut Ui) {
        let core = &self.data["core"];
        if !self.connected || core.is_null() {
            return;
        }
        let mut line = format!(
            "Engine: {}    /    Policy: {}",
            core["route"].as_str().unwrap_or("—"),
            core["policy"].as_str().unwrap_or("—")
        );
        if let Some(k) = core["window"].as_u64().filter(|&k| k > 0) {
            line.push_str(&format!("    /    {k}K context"));
        }
        if let Some(reason) = core["reason"].as_str().filter(|r| !r.is_empty()) {
            line.push_str(&format!("    ·    {reason}"));
        }
        ui.add(Label::new(RichText::new(&line).color(MUTED)).truncate())
            .on_hover_text(line);
    }
    fn name(&self) -> &str {
        MODELS
            .iter()
            .find(|m| m.0 == self.active())
            .map_or("No model loaded", |m| m.1)
    }
    fn new_chat(&mut self) {
        if self.busy {
            return;
        }
        self.page = 2;
        self.source = 0;
        self.chats.push(Chat {
            model: self.active().into(),
            ..Default::default()
        });
        self.current = self.chats.len() - 1;
    }
    fn job(
        &mut self,
        msg: &str,
        run: impl FnOnce(Sender<Event>) -> service::Result<String> + Send + 'static,
    ) {
        if self.busy {
            return;
        }
        self.status = msg.into();
        self.busy = true;
        let tx = self.tx.clone();
        std::thread::spawn(move || {
            let res = run(tx.clone()).map_err(|e| e.to_string());
            let _ = tx.send(Event::Done(res));
        });
    }
    fn receive(&mut self) {
        while let Ok(ev) = self.rx.try_recv() {
            match ev {
                Event::Downloads(result) => {
                    if let Some(downloads) = &mut self.downloads {
                        let changed = downloads.receive(result);
                        for (i, model) in MODELS.iter().enumerate() {
                            if !changed[i] {
                                continue;
                            }
                            if let Some((_, k)) = downloads.saved(model.0) {
                                self.lab.windows[i] = k;
                                self.lab.standard[i] = false;
                                if i == self.selected {
                                    self.window = k;
                                }
                            }
                        }
                    }
                }
                Event::State(d, b, lan) => {
                    if self.remote_host.is_some() {
                        if !self.connected && !self.busy {
                            self.status = "Connected".into();
                        }
                        self.relay_error = None;
                        self.connected = true;
                        self.data = d;
                        if self.chats[self.current].model.is_empty() {
                            self.chats[self.current].model = self.active().into();
                        }
                        continue;
                    }
                    if self.lab.enabled {
                        self.lab_sync(&d);
                    }
                    if d["pid"] != self.data["pid"] || self.experts.is_none() {
                        self.experts = console::placement(&d);
                    }
                    if !self.connected && !self.busy {
                        self.status = "Ready".into()
                    }
                    self.connected = true;
                    self.lan = lan;
                    self.history.push_back(b.load);
                    if self.history.len() > 90 {
                        self.history.pop_front();
                    }
                    self.board = b;
                    self.data = d;
                }
                Event::PanelError(error) => self.status = format!("Failed: {error}"),
                Event::RelayError(error) => {
                    self.connected = false;
                    self.data = Value::Null;
                    self.relay_error = Some(error);
                }
                Event::Offline => {
                    self.connected = false;
                    self.status = "Service or GPU unavailable. Check rf-models in Settings.".into()
                }
                Event::Chunk(t, think) => {
                    let chat = &mut self.chats[self.current];
                    if think {
                        chat.thought += &t
                    } else if let Some(last) = chat.messages.last_mut() {
                        let mut s = last["content"].take().as_str().unwrap_or("").to_owned();
                        s += &t;
                        last["content"] = s.into();
                    }
                }
                Event::ChatSocket(socket) => self.lab.socket = Some(socket),
                Event::Done(res) => {
                    self.lab.socket = None;
                    let res = if std::mem::take(&mut self.lab.stopped) {
                        let c = &mut self.chats[self.current];
                        if c.messages
                            .last()
                            .is_some_and(|m| m["content"].as_str().unwrap_or("").trim().is_empty())
                        {
                            c.messages.pop();
                            if let Some(q) = c.messages.pop() {
                                c.input = q["content"].as_str().unwrap_or("").into();
                            }
                            c.thought.clear();
                        }
                        Ok("Stopped".into())
                    } else {
                        res
                    };
                    if res.is_err() && self.writing {
                        let c = &mut self.chats[self.current];
                        c.messages.pop();
                        if let Some(q) = c.messages.pop() {
                            c.input = q["content"].as_str().unwrap_or("").into();
                        }
                    }
                    self.busy = false;
                    self.writing = false;
                    self.status = res.unwrap_or_else(|e| format!("Failed: {e}"));
                    if self.status.starts_with("Benchmark:") {
                        self.bench.insert(0, self.status.clone())
                    }
                }
            }
        }
    }
    fn nav(&mut self, ctx: &Context) {
        SidePanel::left("side")
            .resizable(false)
            .exact_width(226.)
            .frame(
                Frame::none()
                    .fill(Color32::from_rgb(21, 22, 28))
                    .inner_margin(14.),
            )
            .show(ctx, |ui| {
                ui.horizontal(|ui| {
                    ui.image((self.logo.id(), vec2(36., 34.)));
                    {
                        ui.vertical(|ui| {
                            ui.spacing_mut().item_spacing.y = 1.;
                            title(ui, "Radeon Foundry");
                            muted(ui, "Control Center   /   0.5 dev");
                        });
                    }
                });
                ui.add_space(13.);
                if ui
                    .add_enabled(
                        !self.busy,
                        Button::new(RichText::new("+   New chat").strong())
                            .fill(ACCENT)
                            .min_size(vec2(ui.available_width(), 42.)),
                    )
                    .clicked()
                {
                    self.new_chat()
                }
                ui.add_space(6.);
                for i in [7, 0, 1, 2, 8, 3, 4, 5, 6] {
                    let n = &NAV[i];
                    let sel = i == self.page;
                    let icon = ["⊞", "≡", "✉", "∿", "☷", "⇄", "⚙", "▥", "▤"][i];
                    let text = format!(" {icon}     {n}");
                    if ui
                        .add(
                            Button::new(RichText::new(text).size(16.).color(if sel {
                                RED
                            } else {
                                Color32::from_gray(220)
                            }))
                            .fill(if sel {
                                Color32::from_rgb(61, 28, 40)
                            } else {
                                Color32::TRANSPARENT
                            })
                            .min_size(vec2(ui.available_width(), 37.))
                            .wrap_mode(TextWrapMode::Truncate),
                        )
                        .on_hover_text(*n)
                        .clicked()
                    {
                        self.page = i;
                    }
                }
                {
                    ui.add_space(8.);
                    ui.separator();
                    muted(ui, "Recent chats");
                    let mut count = 0;
                    ScrollArea::vertical()
                        .max_height((ui.available_height() - 118.).max(30.))
                        .show(ui, |ui| {
                            for (i, c) in self.chats.iter().enumerate().rev() {
                                if let Some(q) = c.messages.first() {
                                    count += 1;
                                    if ui
                                        .add_enabled(
                                            !self.busy,
                                            Button::new(q["content"].as_str().unwrap_or(""))
                                                .truncate()
                                                .frame(false),
                                        )
                                        .clicked()
                                    {
                                        self.current = i;
                                        self.page = 2;
                                        self.source = 0
                                    }
                                }
                            }
                            if count == 0 {
                                muted(ui, "No earlier chats")
                            }
                        });
                    ui.with_layout(Layout::bottom_up(Align::Min), |ui| {
                        let b = &self.board;
                        ui.add(
                            ProgressBar::new(b.used / b.total.max(1.))
                                .fill(RED)
                                .desired_height(5.),
                        );
                        muted(ui, format!("{:.1} / {:.1} GiB VRAM", b.used, b.total));
                        ui.strong("Radeon RX 9070 XT");
                        if staged() {
                            self.connect_button(ui);
                            return;
                        }
                        ui.colored_label(
                            if self.lan { RED } else { GREEN },
                            if self.lan {
                                "●  Local Server on"
                            } else {
                                "●  Local Server off"
                            },
                        );
                    });
                }
            });
    }
}
impl eframe::App for Studio {
    fn update(&mut self, ctx: &Context, _: &mut eframe::Frame) {
        self.receive();
        if let Some(downloads) = &mut self.downloads {
            downloads.tick(&self.tx);
        }
        ctx.request_repaint_after(Duration::from_millis(if self.busy { 40 } else { 300 }));
        if self.remote_host.is_some() {
            self.remote_screen(ctx);
        } else if self.lab.enabled {
            self.lab_screen(ctx);
        } else {
            if ctx.input(|i| i.modifiers.command && i.key_pressed(Key::N)) {
                self.new_chat()
            }
            self.nav(ctx);
            if self.page == 7 {
                self.console(ctx);
            } else {
                TopBottomPanel::bottom("status")
                    .frame(Frame::none().fill(BASE).inner_margin(14.))
                    .show(ctx, |ui| {
                        ui.horizontal(|ui| {
                            if self.busy {
                                ui.spinner();
                            }
                            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                if ui.link("Open WebUI ↗").clicked() {
                                    open("http://127.0.0.1:3000/")
                                }
                                if ui.link("Terminal monitor").clicked() {
                                    let _ = Command::new("x-terminal-emulator")
                                        .arg("-e")
                                        .arg(home().join(".local/bin/rf-monitor"))
                                        .spawn();
                                }
                                ui.with_layout(Layout::left_to_right(Align::Center), |ui| {
                                    ui.add(
                                        Label::new(RichText::new(&self.status).color(MUTED))
                                            .truncate(),
                                    )
                                    .on_hover_text(&self.status);
                                });
                            });
                        });
                    });
                CentralPanel::default()
                    .frame(Frame::none().fill(BASE).inner_margin(22.))
                    .show(ctx, |ui| {
                        ui.horizontal(|ui| {
                            ui.label(RichText::new(NAV[self.page]).size(27.).strong());
                            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                if ui
                                    .add_enabled(
                                        self.connected && !self.busy && !self.active().is_empty(),
                                        Button::new("Unload"),
                                    )
                                    .clicked()
                                {
                                    self.job("Unloading…", |_| {
                                        query("/stop", json!({}))?;
                                        Ok("Model unloaded".into())
                                    })
                                }
                                let state = if !self.connected {
                                    "Offline"
                                } else {
                                    self.data["current"]["state"].as_str().unwrap_or(
                                        if self.active().is_empty() {
                                            "Idle"
                                        } else {
                                            "Ready"
                                        },
                                    )
                                };
                                muted(
                                    ui,
                                    format!(
                                        "{state}    /    {} queued",
                                        self.data["waiting"].as_u64().unwrap_or(0)
                                    ),
                                );
                            });
                        });
                        self.core_line(ui);
                        ui.add_space(6.);
                        if self.page == 2 {
                            self.chat(ui)
                        } else {
                            ScrollArea::vertical().id_salt(self.page).show(ui, |ui| {
                                match self.page {
                                    0 => self.overview(ui),
                                    1 => self.models(ui),
                                    3 => self.performance(ui),
                                    4 => self.activity(ui),
                                    5 => self.connections(ui),
                                    8 => self.kv_memory(ui),
                                    _ => self.settings(ui),
                                }
                            });
                        }
                    });
            }
        }
        if self.preview.is_some() {
            self.frames += 1;
            if self.frames == 6 {
                ctx.send_viewport_cmd(ViewportCommand::Screenshot)
            }
            let events = ctx.input(|i| i.events.clone());
            for ev in &events {
                if let EventEgui::Screenshot { image, .. } = ev {
                    let mut ppm =
                        format!("P6\n{} {}\n255\n", image.width(), image.height()).into_bytes();
                    for p in &image.pixels {
                        ppm.extend_from_slice(&p.to_array()[..3])
                    }
                    let _ = fs::write(
                        home().join(format!(
                            "RadeonFoundry/build/rust-{}.ppm",
                            if self.lab.enabled {
                                self.lab.preview_name()
                            } else if self.page == 8 {
                                "KV memory"
                            } else {
                                NAV[self.page]
                            }
                        )),
                        ppm,
                    );
                    ctx.send_viewport_cmd(ViewportCommand::Close)
                }
            }
        }
    }
}
use eg::Event as EventEgui;
use service::Event;
fn main() -> eframe::Result {
    let v2 = remote() || std::env::args().any(|a| a == "--v2");
    let options = eframe::NativeOptions {
        viewport: ViewportBuilder::default()
            .with_inner_size(if v2 { [1420., 880.] } else { [1340., 840.] })
            .with_min_inner_size([990., 680.])
            .with_icon(IconData {
                rgba: include_bytes!("mark.rgba").to_vec(),
                width: 80,
                height: 76,
            }),
        ..Default::default()
    };
    eframe::run_native(
        if v2 {
            "Radeon Foundry Control Center"
        } else {
            "Radeon Foundry Control Center"
        },
        options,
        Box::new(|cc| Ok(Box::new(Studio::new(&cc.egui_ctx)))),
    )
}
