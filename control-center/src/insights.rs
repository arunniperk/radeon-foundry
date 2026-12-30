use super::*;

fn rates(data: &Value, id: &str) -> Vec<f64> {
    let mut recent: Vec<_> = data["rows"]
        .as_array()
        .into_iter()
        .flatten()
        .filter(|r| r["model"] == id && (r["state"].is_null() || r["state"] == "Done"))
        .filter_map(|r| r["rate"].as_f64())
        .filter(|v| v.is_finite() && *v > 0.)
        .take(24)
        .collect();
    recent.reverse();
    recent
}

// Cold-start limits from auto_resources.py. MODELS includes the OS reserve.
fn idle_limit(id: &str, spare_gib: f32) -> Option<u32> {
    match id {
        "qwen4-35b" | "gemma4-26b" if spare_gib < 4. => Some(1250),
        "qwen4-35b" | "nemotron-cascade-3-30b" | "mistral5-nano-95b" => Some(2000),
        "inkling-2-mini" | "gemma4-26b" => Some(1800),
        "qwen38-122b" => Some(1400),
        "muse-glimmer-30b" => Some(1200),
        _ => None,
    }
}

impl Studio {
    pub(super) fn insights(&mut self, ui: &mut Ui) {
        let dim = self.lab.dim();
        let id = MODELS[self.selected].0;
        let values = rates(&self.data, id);
        ui.separator();
        ui.strong("Decode history");
        caption(ui, MODELS[self.selected].1, dim);
        if values.is_empty() {
            caption(ui, "Send a message to record a decode rate.", dim);
        } else {
            let peak = values.iter().copied().fold(0., f64::max);
            let (r, _) = ui.allocate_exact_size(vec2(ui.available_width(), 42.), Sense::hover());
            let p = ui.painter();
            let r = r.shrink(3.);
            for y in [r.top(), r.center().y, r.bottom()] {
                p.line_segment(
                    [pos2(r.left(), y), pos2(r.right(), y)],
                    Stroke::new(1_f32, self.lab.edge()),
                );
            }
            let mut prev = None;
            for (i, v) in values.iter().enumerate() {
                let x = (values.len() - 1 - i) as f32 / (values.len() - 1).max(1) as f32;
                let point = pos2(
                    r.right() - x * r.width(),
                    r.bottom() - (v / peak) as f32 * r.height(),
                );
                if let Some(a) = prev {
                    p.line_segment([a, point], Stroke::new(1.8_f32, RUBY));
                }
                prev = Some(point);
            }
            if let Some(last) = prev {
                p.circle_filled(last, 2.7, RUBY);
            }
            let unit = if values.len() == 1 { "run" } else { "runs" };
            caption(
                ui,
                format!("{} {unit} · 0–{peak:.1} tok/s", values.len()),
                dim,
            );
        }

        ui.strong("Model suggestion");
        let b = &self.board;
        let used = b.used * 1024.;
        let total = b.total * 1024.;
        if !self.connected || !used.is_finite() || used <= 0. || !total.is_finite() || used > total
        {
            caption(ui, "Waiting for local GPU readings.", dim);
            return;
        }
        pair(
            ui,
            "VRAM headroom",
            format!("{:.0} MiB", total.min(15850.) - used),
        );
        if !self.active().is_empty() {
            caption(ui, "Unload to check idle memory for another model.", dim);
            return;
        }
        if !(16000.0..=16384.0).contains(&total) || !b.available.is_finite() || b.available <= 0. {
            caption(ui, "Requires RAM readings and a supported 16 GiB GPU.", dim);
            return;
        }
        let pick = MODELS
            .iter()
            .filter_map(|m| {
                let spare = b.available - m.4 as f32;
                let limit = idle_limit(m.0, spare)?;
                if spare < 0.
                    || used > limit as f32
                    || self
                        .downloads
                        .as_ref()
                        .is_some_and(|d| d.ready(m.0) != Some(true))
                {
                    return None;
                }
                Some((m, limit))
            })
            .min_by_key(|(m, _)| (m.0 != id, m.4));
        if let Some((m, limit)) = pick {
            ui.label(m.1);
            caption(
                ui,
                format!(
                    "{} GiB RAM minimum · idle VRAM ≤ {limit} MiB. Rechecked at load.",
                    m.4
                ),
                dim,
            );
        } else {
            caption(
                ui,
                "Check installed models or free RAM and VRAM before loading.",
                dim,
            );
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn history_uses_only_measured_completed_rates_in_time_order() {
        let data = json!({"rows":[{"model":"a","rate":4}, {"model":"b","rate":7},
            {"model":"a","rate":9,"state":"Cancelled"}, {"model":"a","avg":10},
            {"model":"a","rate":0}, {"model":"a","rate":2,"state":"Done"}]});
        assert_eq!(rates(&data, "a"), [2., 4.]);
    }

    #[test]
    fn tight_ram_reduces_idle_ceiling_only_for_affected_models() {
        assert_eq!(idle_limit("qwen4-35b", 3.99), Some(1250));
        assert_eq!(idle_limit("qwen4-35b", 4.), Some(2000));
        assert_eq!(idle_limit("inkling-2-mini", 0.), Some(1800));
        assert_eq!(idle_limit("unknown", 20.), None);
    }
}
