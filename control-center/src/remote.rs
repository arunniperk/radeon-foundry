use super::*;

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn remote_profile() {
        // Isolate profile flags from concurrent tests of the local client.
        if !remote() {
            assert!(Command::new(std::env::current_exe().unwrap())
                .args(["--exact", "v2::remote::tests::remote_profile"])
                .env("RF_REMOTE", "1")
                .env("RF_CORE_STAGE", "1")
                .env("RF_REMOTE_PORT", "invalid")
                .env("RF_REMOTE_HOST", "desktop")
                .status()
                .unwrap()
                .success());
            return;
        }
        let ctx = Context::default();
        let mut app = Studio::new(&ctx);
        assert!(app.lab.enabled && app.downloads.is_none());
        assert_eq!(app.remote_host.as_deref(), Some("desktop"));
        assert!(query("/monitor", Value::Null)
            .unwrap_err()
            .to_string()
            .contains("RF_REMOTE_PORT"));
        for path in ["/stop", DOWNLOADS] {
            assert!(query(path, json!({}))
                .unwrap_err()
                .to_string()
                .contains("Unavailable"));
        }
        let frame = |app: &mut Studio, event| {
            app.tx.send(event).unwrap();
            app.receive();
            let _ = ctx.run(RawInput::default(), |ctx| app.remote_screen(ctx));
        };
        let state = |id| {
            service::Event::State(
                json!({"active":id, "remote_board":null,"remote_queue":2}),
                Board::default(),
                false,
            )
        };
        frame(&mut app, state("first"));
        app.chats[0].input = "draft".into();
        app.send_selected("first".into(), Some(32));
        assert!(!app.busy);
        frame(&mut app, service::Event::RelayError("offline".into()));
        assert!(!app.connected && app.active().is_empty());
        frame(&mut app, state("second"));
        assert!(app.connected && app.relay_error.is_none());
        app.send_selected("first".into(), None);
        app.send_selected("second".into(), None);
        assert!(!app.busy);
        assert_eq!(app.chats[0].input, "draft");
        app.new_chat();
        assert_eq!(app.chats[app.current].model, "second");
    }

    #[test]
    fn optional_remote_metrics() {
        assert!(telemetry(&Value::Null).is_empty());
        assert_eq!(
            telemetry(&json!({"temp_c":null,"watts":0,"util_pct":45.2})),
            [("Power", "0 W".into()), ("Utilization", "45 %".into())]
        );
    }
}

fn model_name(id: &str) -> &str {
    MODELS.iter().find(|m| m.0 == id).map_or(id, |m| m.1)
}

fn telemetry(board: &Value) -> Vec<(&'static str, String)> {
    [
        ("VRAM used", "vram_mib", "MiB"),
        ("VRAM total", "total_mib", "MiB"),
        ("Temperature", "temp_c", "°C"),
        ("Power", "watts", "W"),
        ("Utilization", "util_pct", "%"),
    ]
    .into_iter()
    .filter_map(|(label, field, unit)| {
        board[field]
            .as_f64()
            .map(|v| (label, format!("{v:.0} {unit}")))
    })
    .collect()
}

impl Studio {
    pub(crate) fn remote_screen(&mut self, ctx: &Context) {
        let active = self.active().to_owned();
        let available = self.connected && !active.is_empty();
        let can_start = available && !self.busy;
        if can_start && ctx.input(|i| i.modifiers.command && i.key_pressed(Key::N)) {
            self.new_chat();
        }
        let frame = || Frame::none().fill(SIDE).inner_margin(14.);
        TopBottomPanel::top("lan-header")
            .frame(frame())
            .show(ctx, |ui| {
                ui.horizontal(|ui| {
                    ui.image((self.logo.id(), vec2(36., 34.)));
                    ui.heading("Radeon Foundry   /   Remote Client");
                    self.connect_button(ui);
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if ui.button("Disconnect").clicked() {
                            ctx.send_viewport_cmd(ViewportCommand::Close);
                        }
                        if self.connected {
                            ui.colored_label(GREEN, "Connected");
                        } else if self.relay_error.is_some() {
                            ui.colored_label(RED, "Reconnecting…");
                        } else {
                            ui.label("Connecting…");
                        }
                        ui.add(
                            Label::new(self.remote_host.as_deref().unwrap_or_default()).truncate(),
                        );
                    });
                });
            });
        TopBottomPanel::bottom("lan-status")
            .frame(frame())
            .show(ctx, |ui| {
                if let Some(error) = &self.relay_error {
                    ui.colored_label(
                        RED,
                        format!("LAN connection lost: {error} · Retrying automatically"),
                    );
                } else if self.status.starts_with("Failed:") {
                    ui.colored_label(RED, &self.status);
                } else {
                    ui.label(&self.status);
                }
            });
        SidePanel::left("lan-sidebar")
            .default_width(275.)
            .width_range(230.0..=330.)
            .frame(frame())
            .show(ctx, |ui| {
                ScrollArea::vertical().show(ui, |ui| {
                    caption(ui, "ACTIVE MODEL", DIM);
                    ui.strong(if !self.connected {
                        "Unavailable"
                    } else if !available {
                        "No model loaded"
                    } else {
                        model_name(&active)
                    });
                    if let Some(q) = self.data["remote_queue"].as_u64() {
                        pair(ui, "Queued", q);
                    }
                    if self.connected {
                        let permitted = self.data["remote_switch"] == true;
                        ui.collapsing("Server models", |ui| {
                            if !permitted {
                                muted(ui, "Only the desktop can change models.");
                            }
                            let mut request = None;
                            for (model, tokens) in
                                self.data["contexts"].as_object().into_iter().flatten()
                            {
                                if !tokens.is_number() {
                                    continue;
                                }
                                let k = window(&self.data, model);
                                if !permitted || model == &active {
                                    ui.label(format!("{} · {k}K", model_name(model)));
                                    continue;
                                }
                                if ui
                                    .add_enabled(
                                        !self.busy,
                                        Button::new(format!("Load {} · {k}K", model_name(model))),
                                    )
                                    .clicked()
                                {
                                    request = Some((model.clone(), k));
                                }
                            }
                            if let Some((model, k)) = request {
                                self.job("Loading on LAN server…", move |_| {
                                    remote_load(&model, k)
                                });
                            }
                        });
                    }
                    ui.separator();
                    caption(ui, "SERVER GPU", DIM);
                    let metrics = telemetry(&self.data["remote_board"]);
                    if metrics.is_empty() {
                        muted(ui, "Telemetry unavailable");
                    }
                    for (label, value) in metrics {
                        pair(ui, label, value);
                    }
                    if let Some(last) = self.data["rows"].as_array().and_then(|r| r.first()) {
                        pair(ui, "Last response", rate(last));
                    }
                    ui.separator();
                    if ui.add_enabled(can_start, primary("+  New chat")).clicked() {
                        self.new_chat();
                    }
                    for (i, chat) in self.chats.iter().enumerate().rev() {
                        ui.add_enabled_ui(!self.busy, |ui| {
                            if ui
                                .selectable_label(i == self.current, chat.title())
                                .clicked()
                            {
                                self.current = i;
                            }
                            caption(ui, model_name(&chat.model), DIM);
                        });
                    }
                });
            });
        let id = self.chats[self.current].model.clone();
        let mismatch = available && id != active;
        CentralPanel::default()
            .frame(Frame::none().fill(BG).inner_margin(16.))
            .show(ctx, |ui| {
                let msg = if !self.connected {
                    "Waiting for the LAN server…"
                } else if !available {
                    "A model must be loaded on the server before you can send."
                } else if mismatch {
                    "The server model changed. Start a new chat to use the active model."
                } else {
                    "Messages are sent to the LAN server."
                };
                if !self.chats[self.current].messages.is_empty() && (!available || mismatch) {
                    ui.colored_label(RED, msg);
                }
                let name = if id.is_empty() {
                    "the LAN server"
                } else {
                    model_name(&id)
                };
                self.chat_panel(
                    ui,
                    &id,
                    name,
                    available && !self.busy && !mismatch,
                    None,
                    msg,
                );
            });
    }
}
