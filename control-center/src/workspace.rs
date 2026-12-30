//! Session-only editor. File contents leave this pane only through explicit copy or insertion.
use super::*;
use std::{io::Read, path::Path};
const MAX_FILE: usize = 64 * 1024;
type Pick = std::result::Result<Option<(String, String)>, String>;

fn read_text(path: &Path) -> Pick {
    if !path.is_file() {
        return Err("Choose a regular text file.".into());
    }
    let file = fs::File::open(path).map_err(|_| "Cannot open that file.")?;
    let mut bytes = Vec::new();
    file.take((MAX_FILE + 1) as u64)
        .read_to_end(&mut bytes)
        .map_err(|_| "Cannot read that file.")?;
    if bytes.len() > MAX_FILE {
        return Err("Choose a file up to 64 KiB.".into());
    }
    if bytes.contains(&0) || bytes.is_empty() {
        return Err("Choose a nonempty UTF-8 text file.".into());
    }
    let text = String::from_utf8(bytes).map_err(|_| "Only UTF-8 text is supported.")?;
    let title = path
        .file_name()
        .unwrap_or_default()
        .to_string_lossy()
        .to_string();
    Ok(Some((title, text)))
}
fn picker() -> Pick {
    let output = Command::new("zenity")
        .args([
            "--file-selection",
            "--title=Open text in workspace · up to 64 KiB",
        ])
        .output()
        .map_err(|_| "File picker unavailable. Paste text into the workspace.")?;
    if !output.status.success() {
        return Ok(None);
    }
    let s = String::from_utf8(output.stdout).map_err(|_| "Unsupported filename.")?;
    read_text(Path::new(s.strip_suffix('\n').unwrap_or(&s)))
}
#[derive(Default)]
pub(super) struct Pane {
    pub open: bool,
    title: String,
    text: String,
    error: String,
    pending: Option<Receiver<Pick>>,
    incoming: Option<(String, String)>,
}
impl Pane {
    pub fn has_content(&self) -> bool {
        !self.text.is_empty() || self.incoming.is_some() || self.pending.is_some()
    }
    pub fn review(&mut self, title: &str, text: &str) {
        self.open = true;
        self.error.clear();
        if !self.text.is_empty() && self.text != text {
            self.incoming = Some((title.into(), text.into()));
        } else {
            self.title = title.into();
            self.text = text.into();
            self.incoming = None;
        }
    }
    pub fn pick(&mut self) {
        self.open = true;
        if self.pending.is_some() {
            return;
        }
        let (tx, rx) = mpsc::channel();
        self.pending = Some(rx);
        std::thread::spawn(move || {
            let _ = tx.send(picker());
        });
    }
    fn insert(&self, input: &mut String) {
        if !input.is_empty() {
            input.push_str("\n\n");
        }
        input.push_str(&format!(
            "--- {} ---\n{}\n--- end of reference ---\n",
            self.title.replace(['\n', '\r'], " "),
            self.text
        ));
    }
    pub fn panel(&mut self, ui: &mut Ui, input: &mut String, busy: bool) {
        if let Some(Ok(result)) = self.pending.as_ref().map(|rx| rx.try_recv()) {
            self.pending = None;
            match result {
                Ok(Some((name, text))) => self.review(&name, &text),
                Err(e) => self.error = e,
                Ok(None) => {}
            }
        }
        if !self.open {
            return;
        }
        let width = ui.available_width();
        let mut draw = |ui: &mut Ui| {
            let insert_shortcut = ui.input_mut(|i| i.consume_key(Modifiers::COMMAND, Key::Enter));
            ui.horizontal(|ui| {
                ui.strong("Workspace");
                if ui.button("Hide").clicked() {
                    self.open = false;
                }
                if ui
                    .add_enabled(self.pending.is_none(), Button::new("Open file"))
                    .clicked()
                {
                    self.pick();
                }
            });
            if !self.error.is_empty() {
                ui.colored_label(RED, &self.error);
            }
            if let Some((name, _)) = &self.incoming {
                ui.label(format!("Replace the current text with {name}?"));
                ui.horizontal(|ui| {
                    if ui.button("Replace").clicked() {
                        (self.title, self.text) = self.incoming.take().unwrap();
                    }
                    if ui.button("Keep edits").clicked() {
                        self.incoming = None;
                    }
                });
            }
            ui.add(
                TextEdit::singleline(&mut self.title)
                    .hint_text("Reference name")
                    .desired_width(f32::INFINITY),
            );
            ui.small(format!(
                "{} bytes · Review before inserting",
                self.text.len()
            ));
            ui.horizontal_wrapped(|ui| {
                if ui.button("Copy").clicked() {
                    ui.ctx().copy_text(self.text.clone());
                }
                if ui
                    .add_enabled(
                        !busy && !self.text.trim().is_empty(),
                        Button::new(RichText::new("Insert into draft").color(Color32::WHITE))
                            .fill(ACCENT),
                    )
                    .on_hover_text("Ctrl+Enter")
                    .clicked()
                    || (insert_shortcut && !busy && !self.text.trim().is_empty())
                {
                    self.insert(input);
                    if width < 640. {
                        self.open = false;
                    }
                }
            });
            ScrollArea::both().id_salt("reference-editor").show(ui,|ui|{
                ui.add(TextEdit::multiline(&mut self.text).code_editor().desired_rows(24).desired_width(f32::INFINITY).hint_text("Paste a snippet, or open a text file. Edits stay here until inserted. No code runs."));
            });
        };
        if width < 640. {
            draw(ui);
        } else {
            SidePanel::right("workbench")
                .default_width(340.)
                .width_range(260.0..=(width - 350.))
                .resizable(true)
                .show_inside(ui, draw);
        }
    }
}

#[derive(Default)]
pub(super) struct Sampling {
    pub top_p: Option<f32>,
}
impl Sampling {
    pub fn controls(&mut self, ui: &mut Ui) {
        let mut enabled = self.top_p.is_some();
        if ui.checkbox(&mut enabled, "Customize Top P").changed() {
            self.top_p = enabled.then_some(0.9);
        }
        if let Some(p) = &mut self.top_p {
            ui.add(Slider::new(p, 0.05..=1.).text("Top P"));
        }
        ui.small("Lower values narrow token choices. Applies at temperature above zero.");
    }
    pub fn apply(&self, body: &mut Value) {
        if let Some(p) = self
            .top_p
            .filter(|_| body["temperature"].as_f64().unwrap_or(0.) > 0.)
        {
            body["top_p"] = json!(p);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn attachment_review() {
        let p = std::env::temp_dir().join(format!("rf-doc-{}", std::process::id()));
        fs::write(&p, [0, 12]).unwrap();
        assert!(read_text(&p).is_err());
        fs::write(&p, vec![65; MAX_FILE + 1]).unwrap();
        assert!(read_text(&p).is_err());
        fs::write(&p, "# example π").unwrap();
        let (title, doc) = read_text(&p).unwrap().unwrap();
        fs::remove_file(p).unwrap();
        let mut pane = Pane::default();
        pane.review(&title, &doc);
        pane.review("replace", "different");
        let mut input = "Review".to_string();
        pane.insert(&mut input);
        assert!(input.starts_with("Review\n\n--- rf-doc-"));
        assert!(input.contains("π"));
        assert!(!input.contains("different"));
    }
    #[test]
    fn defaults_and_greedy_omit_sampling() {
        let mut b = json!({"temperature":0.7});
        Sampling::default().apply(&mut b);
        assert!(b["top_p"].is_null());
        let p = Sampling { top_p: Some(0.75) };
        p.apply(&mut b);
        assert_eq!(b["top_p"], 0.75);
        let mut b = json!({"temperature":0});
        p.apply(&mut b);
        assert!(b["top_p"].is_null());
    }
}
