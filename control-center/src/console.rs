use super::*;
use std::io::Read;
const INK: Color32 = Color32::from_rgb(9, 11, 14);
const WHITE: Color32 = Color32::from_rgb(233, 237, 240);
const GRAY: Color32 = Color32::from_rgb(140, 151, 162);
const LINE: Color32 = Color32::from_rgb(40, 45, 52);
fn counts(s: &str) -> Option<(u64, u64)> {
    s.lines().rev().find_map(|l| {
        let field = |k: &str| {
            l.split_whitespace()
                .find_map(|v| v.strip_prefix(k)?.parse::<u64>().ok())
        };
        let (a, b) = (field("expert_slots=")?, field("expert_slots_full=")?);
        (b > 0 && a <= b).then_some((a, b))
    })
}
pub(super) fn placement(d: &Value) -> Option<(u64, u64)> {
    if d["active"] != "qwen4-35b" || !d["pid"].is_number() {
        return None;
    }
    let mut s = Vec::new();
    fs::File::open(launcher().join("engine.log"))
        .ok()?
        .take(131072)
        .read_to_end(&mut s)
        .ok()?;
    counts(&String::from_utf8_lossy(&s))
}
fn txt(p: &Painter, x: f32, y: f32, size: f32, c: Color32, t: impl ToString) {
    p.text(pos2(x, y), Align2::LEFT_TOP, t, FontId::monospace(size), c);
}
fn num(v: &Value) -> String {
    v.as_u64().map_or("—".into(), |v| v.to_string())
}
fn dec(v: &Value) -> String {
    v.as_f64().map_or("—".into(), |v| format!("{v:.1}"))
}
fn graph(p: &Painter, r: Rect, rows: &[Value], k: &str) {
    let v: Vec<_> = rows
        .iter()
        .take(32)
        .rev()
        .map(|r| r[k].as_f64().map(|a| a as f32))
        .collect();
    let max = v.iter().flatten().copied().fold(1., f32::max) * 1.15;
    for f in [0., 0.5, 1.] {
        p.hline(
            r.x_range(),
            r.bottom() - f * r.height(),
            Stroke::new(1_f32, LINE),
        );
    }
    if !v.iter().any(Option::is_some) {
        txt(
            p,
            r.left(),
            r.center().y - 8.,
            12.,
            GRAY,
            "Awaiting engine timings",
        );
        return;
    }
    txt(p, r.left(), r.top() + 3., 11., GRAY, format!("{max:.0}"));
    let mut prev: Option<Pos2> = None;
    for (i, n) in v.iter().enumerate() {
        let Some(a) = n else {
            prev = None;
            continue;
        };
        let x = r.right()
            - 3.
            - (v.len() - 1 - i) as f32 * (r.width() - 6.) / (v.len().max(6) - 1) as f32;
        let pt = pos2(x, r.bottom() - a / max * r.height());
        if let Some(q) = prev {
            p.add(Shape::convex_polygon(
                vec![q, pt, pos2(x, r.bottom()), pos2(q.x, r.bottom())],
                Color32::from_rgb(27, 31, 36),
                Stroke::NONE,
            ));
            p.line_segment([q, pt], Stroke::new(1.4_f32, WHITE));
        }
        p.circle_filled(pt, 2.5, if i + 1 == v.len() { RED } else { WHITE });
        prev = Some(pt);
    }
}
fn cells(p: &Painter, r: Rect, f: f32) {
    let cols = 37;
    let step = r.width() / 37.5;
    let h = step * 0.866;
    let n = ((r.height() - step) / h) as usize + 1;
    let filled = (f.clamp(0., 1.) * (cols * n) as f32).round() as usize;
    for i in 0..cols * n {
        let row = i / cols;
        let x = r.left() + step * ((i % cols) as f32 + 0.5 + 0.5 * (row % 2) as f32);
        let y = r.bottom() - step * 0.56 - h * row as f32;
        let color = if i < filled {
            Color32::from_rgb(193 + (row * 47 / n) as u8, 38, 65)
        } else {
            LINE
        };
        p.add(Shape::convex_polygon(
            (0..6)
                .map(|k| {
                    let a = k as f32 * std::f32::consts::PI / 3.;
                    pos2(x, y) + vec2(a.sin(), a.cos()) * (step * 0.52)
                })
                .collect(),
            color,
            Stroke::NONE,
        ));
    }
}
fn pair(ui: &mut Ui, k: &str, v: impl ToString) {
    ui.horizontal(|ui| {
        ui.label(RichText::new(k).size(13.).color(GRAY));
        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
            ui.label(RichText::new(v.to_string()).monospace().color(WHITE));
        });
    });
}
fn head(ui: &mut Ui, t: &str) {
    ui.label(RichText::new(t).monospace().size(12.).color(MUTED));
}
impl Studio {
    pub(super) fn engine_panel(&mut self, ui: &mut Ui) {
        SidePanel::right("engine-panel")
            .resizable(true)
            .default_width(285.)
            .width_range(236.0..=ui.available_width() * 0.45)
            .frame(card())
            .show_inside(ui, |ui| {
                ScrollArea::vertical().show(ui, |ui| {
                    let id = self.active();
                    let b = &self.board;
                    let rows: Vec<_> = self.data["rows"]
                        .as_array()
                        .into_iter()
                        .flatten()
                        .filter(|r| r["model"] == id && r["state"] == "Done")
                        .cloned()
                        .collect();
                    let last = rows.first().unwrap_or(&Value::Null);
                    head(ui, "ENGINE   /   LAST REPLY");
                    ui.label(RichText::new(rate(last)).size(24.).monospace().strong());
                    let (r, _) =
                        ui.allocate_exact_size(vec2(ui.available_width(), 66.), Sense::hover());
                    graph(ui.painter(), r, &rows, "rate");
                    pair(ui, "Prefill · tok/s", dec(&last["prefill"]));
                    pair(ui, "Output tokens", num(&last["output"]));
                    pair(ui, "Cached tokens", num(&last["cached"]));
                    ui.separator();
                    head(ui, "CONTEXT   /   LAST REQUEST");
                    let window = self.data["contexts"][id].as_u64().unwrap_or(0);
                    if let (Some(prompt), Some(output), true) =
                        (last["prompt"].as_u64(), last["output"].as_u64(), window > 0)
                    {
                        let used = prompt.saturating_add(output);
                        pair(ui, "Tokens", format!("{used} / {window}"));
                        ui.add(
                            ProgressBar::new(used as f32 / window as f32)
                                .desired_height(6.)
                                .fill(RED),
                        );
                    } else {
                        muted(ui, "No token counts yet");
                    }
                    ui.separator();
                    head(ui, "HARDWARE");
                    for (k, v, m) in [
                        ("VRAM", b.used, b.total),
                        ("RAM", b.ram - b.available, b.ram),
                    ] {
                        if m > 0. && v.is_finite() {
                            pair(ui, k, format!("{v:.1} / {m:.1} GiB"));
                            ui.add(ProgressBar::new(v / m).desired_height(6.).fill(RED));
                        }
                    }
                    if let Some((current, total)) = self.experts {
                        pair(ui, "GPU expert slots", format!("{current} / {total}"));
                    }
                    pair(ui, "GTT mapped", format!("{:.2} GiB", b.gtt));
                    if ui.link("RF Memory planner").clicked() {
                        self.page = 8;
                    }
                    pair(ui, "GPU load", format!("{:.0}%", b.load));
                    pair(ui, "Power", format!("{:.0} W", b.watts));
                    if ui.link("Open Console  ↗").clicked() {
                        self.page = 7;
                    }
                });
            });
    }
    pub fn console(&mut self, ctx: &Context) {
        let frame = |y| {
            Frame::none()
                .fill(INK)
                .inner_margin(Margin::symmetric(22., y))
                .stroke(Stroke::new(1_f32, LINE))
        };
        TopBottomPanel::top("console-top")
            .frame(frame(10.))
            .show(ctx, |ui| {
                ui.visuals_mut().override_text_color = Some(WHITE);
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Console").strong().size(20.));
                    ui.separator();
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
                    if ui
                        .button(format!(
                            "{}   ·   {state}  ▾",
                            if self.active().is_empty() {
                                "Select model"
                            } else {
                                self.name()
                            }
                        ))
                        .clicked()
                    {
                        self.page = 1;
                    }
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        ui.menu_button("•••", |ui| {
                            for i in [0, 1, 3, 4, 5, 6] {
                                if ui.button(NAV[i]).clicked() {
                                    self.page = i;
                                    ui.close_menu();
                                }
                            }
                            if ui
                                .add_enabled(
                                    !self.active().is_empty() && !self.busy,
                                    Button::new("Unload model"),
                                )
                                .clicked()
                            {
                                self.job("Unloading…", |_| {
                                    query("/stop", json!({}))?;
                                    Ok("Model unloaded".into())
                                });
                                ui.close_menu();
                            }
                        });
                        if ui
                            .add(
                                Button::new(
                                    RichText::new(if self.lan {
                                        "Local Server · On"
                                    } else {
                                        "Local Server"
                                    })
                                    .color(RED),
                                )
                                .stroke(Stroke::new(1_f32, ACCENT))
                                .fill(INK),
                            )
                            .on_hover_text("Manage Local Server access over the private network")
                            .clicked()
                        {
                            self.page = 5;
                        }
                        ui.separator();
                        for (s, i) in [("Chat", 2), ("Requests", 4)] {
                            if ui
                                .add(
                                    Button::new(RichText::new(s).color(if i == 7 {
                                        WHITE
                                    } else {
                                        GRAY
                                    }))
                                    .frame(false),
                                )
                                .clicked()
                            {
                                self.page = i;
                            }
                        }
                    });
                });
            });
        if !self.lab.enabled {
            TopBottomPanel::bottom("console-foot")
                .frame(frame(7.))
                .show(ctx, |ui| {
                    self.core_line(ui);
                    let s = if self.busy || !self.connected || self.status.starts_with("Failed") {
                        &self.status
                    } else {
                        self.data["events"][0].as_str().unwrap_or(&self.status)
                    };
                    ui.horizontal(|ui| {
                        ui.colored_label(if self.connected { GREEN } else { RED }, "●");
                        ui.add(Label::new(RichText::new(s).monospace().color(MUTED)).truncate());
                    });
                });
        }
        CentralPanel::default()
            .frame(
                Frame::none()
                    .fill(INK)
                    .inner_margin(Margin::symmetric(30., 19.)),
            )
            .show(ctx, |ui| {
                ui.visuals_mut().override_text_color = Some(WHITE);
                let rows = self.data["rows"]
                    .as_array()
                    .map(Vec::as_slice)
                    .unwrap_or_default();
                let last = rows
                    .iter()
                    .find(|row| {
                        row["state"] == "Done"
                            && (row["output"].is_number() || row["rate"].is_number())
                    })
                    .unwrap_or(&Value::Null);
                let h = (ui.available_height() * 0.51).clamp(257., 440.);
                let (r, _) = ui.allocate_exact_size(vec2(ui.available_width(), h), Sense::hover());
                let p = ui.painter();
                let w = r.width();
                let y = r.top();
                let yb = r.bottom() - 14.;
                for (i, key) in ["rate", "prefill"].iter().enumerate() {
                    let x = r.left() + [0., 0.354][i] * w;
                    let width = [0.300, 0.243][i] * w;
                    txt(
                        p,
                        x,
                        y,
                        13.,
                        MUTED,
                        ["DECODE   last reply", "PREFILL   last read"][i],
                    );
                    let (value, unit) = if i == 0 && last["rate"].is_null() {
                        if last["avg"].is_number() {
                            (dec(&last["avg"]), "est. tok/s")
                        } else {
                            (dec(&last["wall"]), "overall tok/s")
                        }
                    } else {
                        (dec(&last[*key]), "tok/s")
                    };
                    let size = (if i == 0 { w * 0.078 } else { w * 0.039 })
                        .min((width - unit.len() as f32 * 8. - 8.) / (value.len() as f32 * 0.61));
                    let bounds = p.text(
                        pos2(x, y + 18.),
                        Align2::LEFT_TOP,
                        &value,
                        FontId::monospace(size),
                        WHITE,
                    );
                    if value != "—" {
                        txt(
                            p,
                            bounds.right() + 6.,
                            bounds.bottom() - 24.,
                            12.,
                            GRAY,
                            unit,
                        );
                    }
                    let desc = if i == 0 {
                        format!(
                            "{}  ·  {}",
                            last["model"].as_str().unwrap_or("1 slot"),
                            self.data["current"]["state"]
                                .as_str()
                                .unwrap_or(if self.connected { "idle" } else { "offline" })
                        )
                    } else {
                        format!(
                            "{} prompt  ·  {} cached",
                            num(&last["prompt"]),
                            num(&last["cached"])
                        )
                    };
                    txt(p, x, bounds.bottom() + 4., 12., GRAY, desc);
                    graph(
                        p,
                        Rect::from_min_max(pos2(x, y + h * 0.53), pos2(x + width, yb)),
                        rows,
                        key,
                    );
                }
                let x = r.left() + w * 0.654;
                let b = &self.board;
                let (heading, c, f, other, caption) = if let Some((used, total)) = self.experts {
                    let f = used as f32 / total as f32;
                    (
                        "EXPERT SLOTS",
                        "Host tier",
                        f,
                        1. - f,
                        format!("{used} of {total} slots  ·  allocated capacity"),
                    )
                } else {
                    (
                        "MEMORY",
                        "System RAM",
                        b.used / b.total,
                        1. - b.available / b.ram,
                        format!("{:.2} / {:.2} GiB  ·  board VRAM", b.used, b.total),
                    )
                };
                txt(p, x, y, 13., MUTED, heading);
                for (j, (name, ratio)) in [("VRAM", f), (c, other)].iter().enumerate() {
                    let u = x + w * 0.18 * j as f32;
                    txt(p, u, y + 30., 13., GRAY, name);
                    txt(
                        p,
                        u,
                        y + 49.,
                        19.,
                        WHITE,
                        if ratio.is_finite() {
                            format!("{:.1}%", ratio * 100.)
                        } else {
                            "—".into()
                        },
                    );
                }
                cells(
                    p,
                    Rect::from_min_max(pos2(x, y + h * 0.31), pos2(r.right(), yb - 32.)),
                    f,
                );
                txt(p, x, yb - 13., 12., GRAY, caption);
                ui.horizontal(|ui| {
                    for (i, name) in ["Requests", "Slots", "Hardware", "Logs"].iter().enumerate() {
                        let resp = ui.add(
                            Button::new(RichText::new(*name).color(if self.tab == i {
                                WHITE
                            } else {
                                GRAY
                            }))
                            .frame(false),
                        );
                        if resp.clicked() {
                            self.tab = i;
                        }
                        if self.tab == i {
                            ui.painter().hline(
                                resp.rect.x_range(),
                                resp.rect.bottom() + 3.,
                                Stroke::new(2_f32, RED),
                            );
                        }
                    }
                });
                ui.separator();
                ui.spacing_mut().item_spacing.y = 5.;
                match self.tab {
                    0 => self.requests(ui, rows, last),
                    1 => {
                        head(ui, "SINGLE ENGINE SLOT");
                        let cur = &self.data["current"];
                        for (k, v) in [
                            ("Model", self.name().to_owned()),
                            ("State", cur["state"].as_str().unwrap_or("Idle").into()),
                            ("Waiting", num(&self.data["waiting"])),
                            ("Process", num(&self.data["pid"])),
                            ("Port", num(&self.data["port"])),
                            ("Stream chunks", num(&cur["chunks"])),
                            ("Auto-unload in seconds", num(&self.data["expires"])),
                        ] {
                            pair(ui, k, v);
                        }
                    }
                    2 => {
                        ui.columns(2, |cols| {
                            let u = &mut cols[0];
                            head(u, "RADEON RX 9070 XT");
                            pair(u, "GPU utilization", format!("{:.0}%", b.load));
                            pair(u, "Power", format!("{:.1} W", b.watts));
                            pair(u, "Fan", format!("{:.0} rpm", b.fan));
                            pair(
                                u,
                                "Edge / junction / memory",
                                format!(
                                    "{:.0} / {:.0} / {:.0} °C",
                                    b.temps[0], b.temps[1], b.temps[2]
                                ),
                            );
                            self.meters(&mut cols[1]);
                        });
                    }
                    _ => {
                        ScrollArea::vertical().show(ui, |ui| {
                            for e in self.data["events"].as_array().into_iter().flatten() {
                                ui.monospace(e.as_str().unwrap_or(""));
                            }
                        });
                    }
                }
            });
    }
    fn requests(&self, ui: &mut Ui, rows: &[Value], last: &Value) {
        let w = ui.available_width();
        let h = ui.available_height();
        let x = ui.cursor().left();
        let y = ui.cursor().top();
        for (i, (start, width)) in [(0., 0.38), (0.41, 0.166), (0.605, 0.184), (0.813, 0.187)]
            .into_iter()
            .enumerate()
        {
            let rect = Rect::from_min_size(pos2(x + w * start, y), vec2(w * width, h));
            ui.allocate_new_ui(UiBuilder::new().max_rect(rect).id_salt(i), |ui| {
                ui.set_clip_rect(rect);
                ui.spacing_mut().item_spacing.x = 5.;
                match i {
                    0 => {
                        head(ui, "QUEUE");
                        let queue = self.data["waiting"].as_u64().unwrap_or(0);
                        let cur = &self.data["current"];
                        ui.label(
                            RichText::new(if !self.connected {
                                "Service offline".into()
                            } else if let Some(s) = cur["state"].as_str() {
                                format!("{s}  ·  {}  ·  {queue} waiting", rate(cur))
                            } else {
                                format!("{queue} waiting  ·  slot available")
                            })
                            .monospace()
                            .color(GRAY),
                        );
                        ui.add_space(7.);
                        head(ui, "RECENT REQUESTS");
                        let line = |ui: &mut Ui, items: [String; 5], color| {
                            let (r, res) = ui.allocate_exact_size(
                                vec2(ui.available_width(), 20.),
                                Sense::hover(),
                            );
                            for (j, v) in items.iter().enumerate() {
                                txt(
                                    ui.painter(),
                                    r.left() + [0., 0.22, 0.49, 0.655, 0.833][j] * r.width(),
                                    r.top(),
                                    12.,
                                    if j == 1 && color == WHITE { RED } else { color },
                                    v,
                                );
                            }
                            res
                        };
                        line(
                            ui,
                            ["Time", "Model", "Out", "Rate", "Sec"].map(String::from),
                            GRAY,
                        );
                        ScrollArea::vertical().show(ui, |ui| {
                            if rows.is_empty() {
                                muted(ui, "Send a message to start recording.");
                            }
                            for row in rows {
                                let m = row["model"].as_str().unwrap_or("—");
                                line(
                                    ui,
                                    [
                                        row["clock"].as_str().unwrap_or("—").into(),
                                        m.chars().take(10).collect(),
                                        num(&row["output"]),
                                        dec(&row["rate"]),
                                        dec(&row["elapsed"]),
                                    ],
                                    WHITE,
                                )
                                .on_hover_text(format!(
                                    "{m}  ·  {}  ·  {}",
                                    row["state"],
                                    rate(row)
                                ));
                            }
                        });
                    }
                    1 => {
                        let n = rows.len().min(12);
                        head(ui, "TOKENS PER REQUEST");
                        ui.horizontal(|ui| {
                            ui.colored_label(GRAY, "Prompt");
                            ui.colored_label(RED, "Output");
                        });
                        let (r, _) = ui.allocate_exact_size(
                            vec2(ui.available_width(), ui.available_height() - 8.),
                            Sense::hover(),
                        );
                        let p = ui.painter();
                        let max = rows
                            .iter()
                            .take(n)
                            .flat_map(|v| [&v["prompt"], &v["output"]])
                            .filter_map(Value::as_u64)
                            .max()
                            .unwrap_or(1)
                            .max(1);
                        let step = r.width() / n.max(1) as f32;
                        for (j, row) in rows.iter().take(n).enumerate() {
                            let bar = Rect::from_min_size(
                                pos2(r.right() - (j + 1) as f32 * step, r.top()),
                                vec2(step, r.height() - 19.),
                            );
                            let hover = ui.interact(bar, ui.id().with(("bar", j)), Sense::hover());
                            if hover.hovered() {
                                p.rect_filled(bar, 3., PANEL);
                            }
                            hover.on_hover_text(format!(
                                "{}   {}\nPrompt: {}   Output: {}\nCached: {}   {}",
                                row["clock"].as_str().unwrap_or("—"),
                                row["model"].as_str().unwrap_or("—"),
                                num(&row["prompt"]),
                                num(&row["output"]),
                                num(&row["cached"]),
                                rate(row)
                            ));
                            let slot = step.min(26.);
                            for (k, key) in ["prompt", "output"].iter().enumerate() {
                                let a = bar.center().x - 0.43 * slot + slot * k as f32 * 0.46;
                                let height = (r.height() - 40.)
                                    * row[*key].as_u64().unwrap_or(0) as f32
                                    / max as f32;
                                p.rect_filled(
                                    Rect::from_min_size(
                                        pos2(a, r.bottom() - 22. - height),
                                        vec2(slot * 0.4, height),
                                    ),
                                    0.,
                                    [GRAY, RED][k],
                                );
                            }
                        }
                        txt(p, r.left(), r.bottom() - 15., 11., GRAY, "Oldest");
                        txt(p, r.right() - 42., r.bottom() - 15., 11., GRAY, "Latest");
                        if n > 0 {
                            txt(p, r.left(), r.top(), 11., GRAY, max);
                        }
                    }
                    2 => {
                        head(ui, "LAST REQUEST");
                        pair(ui, "Prompt", num(&last["prompt"]));
                        pair(ui, "Cached", num(&last["cached"]));
                        pair(
                            ui,
                            "First token",
                            last["ttft"]
                                .as_f64()
                                .map_or("—".into(), |v| format!("{v:.2} s")),
                        );
                        ui.add_space(7.);
                        head(ui, "BEST  ·  RECENT");
                        for (name, k) in [("Decode", "rate"), ("Prefill", "prefill")] {
                            pair(
                                ui,
                                name,
                                rows.iter()
                                    .filter_map(|v| v[k].as_f64())
                                    .reduce(f64::max)
                                    .map_or("—".into(), |v| format!("{v:.1}")),
                            );
                        }
                    }
                    _ => {
                        head(ui, "SERVICE");
                        pair(ui, "Requests", num(&self.data["count"]));
                        let sec = self.data["uptime"].as_u64().unwrap_or(0);
                        pair(ui, "Uptime", format!("{}h {}m", sec / 3600, sec / 60 % 60));
                        ui.add_space(7.);
                        head(ui, &format!("REPORTED  ·  LAST {}", rows.len()));
                        for (name, key) in [
                            ("Output", "output"),
                            ("Prompt", "prompt"),
                            ("Cached", "cached"),
                        ] {
                            let sum = rows
                                .iter()
                                .filter_map(|v| v[key].as_u64())
                                .reduce(u64::saturating_add);
                            pair(ui, name, sum.map_or("—".into(), |v| v.to_string()));
                        }
                    }
                }
            });
        }
    }
}
#[test]
fn placement_requires_real_counters() {
    assert_eq!(
        counts("VRAM expert_slots=30 expert_slots_full=40"),
        Some((30, 40))
    );
    for s in ["", "expert_slots=5", "expert_slots=1 expert_slots_full=0"] {
        assert_eq!(counts(s), None);
    }
}
