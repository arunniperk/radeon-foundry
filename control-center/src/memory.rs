use super::*;
const WARN: Color32 = Color32::from_rgb(255, 186, 79);
fn bands(n: u32) -> [u32; 4] {
    let keep = (n / 4).min(1024);
    [keep, n - keep * 2, keep, 512]
}
impl Studio {
    pub(super) fn kv_memory(&mut self, ui: &mut Ui) {
        let base = home().join("RadeonFoundry/Profiles/B/kvmem");
        let script = home().join("RadeonFoundry/build/rf-v04/kvmem_probe.py");
        let compiled = ["hip/bin/llama-kvmem-cli", "hip/llama-kvmem-cli"]
            .iter()
            .any(|p| base.join(p).is_file());
        let last: Value = fs::read(base.join("latest.json"))
            .ok()
            .and_then(|s| serde_json::from_slice(&s).ok())
            .unwrap_or_default();
        let b = &self.board;
        let ready = self.connected
            && !self.busy
            && self.active().is_empty()
            && b.used > 0.
            && b.used * 1024. <= 1900.
            && b.total > 0.
            && compiled
            && script.is_file();
        muted(
            ui,
            "Profile B    /    RF Memory    /    Isolated Gemma 4 test • 32K context",
        );
        ui.add_space(6.);
        card().show(ui, |ui| {
            ui.set_width(ui.available_width());
            let live = self.connected && b.total > 0.;
            ui.horizontal(|ui| {
                title(ui, "Radeon memory pressure");
                ui.colored_label(if live {GREEN} else {WARN}, if live {"Live · RX 9070 XT"} else {"Sensors offline"});
            });
            if live {
                let stats = [
                    ("Board VRAM", format!("{:.2} / {:.2} GiB", b.used,b.total)),
                    ("GTT mapped", format!("{:.2} GiB",b.gtt)),
                    ("RAM available", format!("{:.2} GiB",b.available)),
                ];
                ui.columns(3, |u| {
                    for (col,(label,val)) in u.iter_mut().zip(stats) {
                        muted(col,label);
                        col.label(RichText::new(val).monospace().size(18.));
                    }
                });
                ui.add(ProgressBar::new((b.used/b.total).clamp(0.,1.)).desired_height(8.).fill(RED));
                let free = 15850. - b.used*1024.;
                muted(ui,format!("{free:.0} MiB to the 15,850 MiB board limit. GTT is shown separately from available RAM."));
            }
        });
        card().show(ui, |ui| {
            ui.set_width(ui.available_width());
            title(ui,"GPU working set");
            ui.horizontal_wrapped(|ui| {
                for n in [2048,4096,8192,16384] {
                    ui.selectable_value(&mut self.kv_budget,n,format!("{}K",n/1024));
                }
                muted(ui,"+ 512 generation tokens");
            });
            let budget=self.kv_budget;
            let (r,_)=ui.allocate_exact_size(vec2(ui.available_width(),16.),Sense::hover());
            let mut x=r.left();
            let colors=[Color32::from_rgb(131,188,255),RED,Color32::from_rgb(185,162,255),WARN];
            for (n,col) in bands(budget).into_iter().zip(colors) {
                let w=r.width()*n as f32/(budget+512) as f32;
                ui.painter().rect_filled(Rect::from_min_size(pos2(x,r.top()),vec2(w-1.,16.)),2.,col);
                x+=w;
            }
            let labels=["Prefix","Retrieved","Recent","Generation"];
            ui.horizontal_wrapped(|ui| {
                for ((k,n),col) in labels.into_iter().zip(bands(budget)).zip(colors) {
                    ui.colored_label(col,format!("{k}  {n}"));
                }
            });
            muted(ui,"Token plan for global attention. Sliding windows stay native. Host cache limit 4 GiB · SSD off.");
            ui.separator();
            ui.horizontal_wrapped(|ui| {
                if ui.add_enabled(ready,Button::new("Run recall test").fill(ACCENT)).clicked() {
                    self.job("Testing Gemma retrieval…",move |_| {
                        let out=Command::new("python3").arg("-B").arg(script)
                            .args(["--budget",&budget.to_string(),"--rows","4800"]).output()?;
                        if !out.status.success() {
                            return Err("Test stopped. Check the latest run and memory guard.".into());
                        }
                        Ok("Synthetic recall passed".into())
                    });
                }
                if ui.button("View evidence").clicked() {open(&base);}
                muted(ui,if !compiled {"Worker unavailable"} else if ready {"Local worker available"} else {"Requires idle GPU and ≤1,900 MiB used"});
            });
        });
        card().show(ui, |ui| {
            ui.set_width(ui.available_width());
            title(ui, "Last synthetic recall");
            if last.is_null() {
                muted(
                    ui,
                    "No completed local run. Desktop inference still uses its original engine.",
                );
            } else {
                let num = |k: &str| {
                    last[k]
                        .as_f64()
                        .map(|v| format!("{v:.1}"))
                        .unwrap_or_else(|| "—".into())
                };
                ui.horizontal_wrapped(|ui| {
                    let ok = last["verified"] == true && last["exact"] == true;
                    ui.colored_label(
                        if ok { GREEN } else { WARN },
                        if ok {
                            "Verified · exact match"
                        } else {
                            "Unverified or mismatched"
                        },
                    );
                    ui.monospace(format!(
                        "{} prompt tokens   /   {} budget   /   {} MiB peak",
                        num("TRACE_n_prompt"),
                        num("budget"),
                        num("peak")
                    ));
                });
                muted(
                    ui,
                    format!(
                        "Prefill {} tok/s    ·    Retrieval {} ms    ·    Replay {} ms",
                        num("STAGE_prefill_toks"),
                        num("STAGE_retrieval_ms"),
                        num("STAGE_replay_wall_ms")
                    ),
                );
            }
        });
    }
}
#[test]
fn budgets() {
    for n in [2048, 4096, 8192, 16384] {
        assert_eq!(bands(n).iter().sum::<u32>(), n + 512);
    }
}
