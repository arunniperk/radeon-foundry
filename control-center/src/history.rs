//! In-memory history. The live chat for each model stays in its normal Studio slot.
use super::*;

#[derive(Default)]
pub(super) struct Session {
    pinned: bool,
    folder: String,
    number: usize,
}

#[derive(Default)]
pub(super) struct History {
    pub open: bool,
    archived: Vec<(usize, Chat)>,
    next_number: usize,
    query: String,
    folder: Option<String>,
    focus: bool,
}

impl Chat {
    fn worth_saving(&self) -> bool {
        !self.messages.is_empty()
            || self.work.has_content()
            || !self.input.is_empty()
            || self.session.pinned
            || !self.session.folder.trim().is_empty()
    }

    fn matches_search(&self, model: usize, query: &str) -> bool {
        let contains = |text: &str| text.to_lowercase().contains(query);
        query.is_empty()
            || contains(MODELS[model].0)
            || contains(MODELS[model].1)
            || contains(&self.session.folder)
            || contains(&self.input)
            || self
                .messages
                .iter()
                .any(|m| m["content"].as_str().is_some_and(contains))
    }

    pub(super) fn title(&self) -> String {
        let text = self
            .messages
            .first()
            .and_then(|m| m["content"].as_str())
            .unwrap_or(&self.input);
        text.trim()
            .lines()
            .next()
            .unwrap_or("Empty chat")
            .chars()
            .take(90)
            .collect()
    }
}

impl History {
    pub(super) fn recent(&mut self, ui: &mut Ui, chats: &mut [Chat], busy: bool) -> Option<usize> {
        let mut chosen = None;
        for (index, (_, chat)) in self.archived.iter().enumerate().rev().take(20) {
            if ui
                .add_enabled(!busy, Button::new(chat.title()).truncate().frame(false))
                .clicked()
            {
                chosen = Some(index);
            }
        }
        chosen.map(|index| self.restore(index, chats))
    }
    pub fn toggle(&mut self) {
        self.open = !self.open;
        self.focus = self.open;
        self.query.clear();
        self.folder = None;
    }

    pub fn archive(&mut self, model: usize, chat: &mut Chat) {
        let previous = std::mem::take(chat);
        if previous.worth_saving() {
            self.archived.push((model, previous));
        }
        self.next_number += 1;
        chat.session.number = self.next_number;
    }

    fn restore(&mut self, index: usize, chats: &mut [Chat]) -> usize {
        let (model, saved) = self.archived.remove(index);
        let previous = std::mem::replace(&mut chats[model], saved);
        if previous.worth_saving() {
            self.archived.push((model, previous));
        }
        model
    }

    pub fn panel(
        &mut self,
        ui: &mut Ui,
        chats: &mut [Chat],
        current: usize,
        busy: bool,
    ) -> Option<usize> {
        let escape = ui.input_mut(|i| i.consume_key(Modifiers::NONE, Key::Escape));
        ui.horizontal(|ui| {
            ui.heading("History");
            if ui.button("Close  Esc").clicked() || escape {
                self.open = false;
            }
        });
        ui.small("This session only · Ctrl+N for a new chat");
        let enter = ui.input_mut(|i| i.consume_key(Modifiers::NONE, Key::Enter));
        let search = ui.add(
            TextEdit::singleline(&mut self.query)
                .desired_width(f32::INFINITY)
                .hint_text("Search messages, drafts, models or folders"),
        );
        if std::mem::take(&mut self.focus) {
            search.request_focus();
        }
        let query = self.query.trim().to_lowercase();
        let mut rows: Vec<_> = chats
            .iter_mut()
            .enumerate()
            .filter(|(_, c)| c.worth_saving())
            .map(|(model, chat)| (model, None, chat))
            .chain(
                self.archived
                    .iter_mut()
                    .enumerate()
                    .rev()
                    .map(|(i, (model, chat))| (*model, Some(i), chat)),
            )
            .collect();
        let folders: std::collections::BTreeSet<_> = rows
            .iter()
            .map(|(_, _, chat)| chat.session.folder.trim())
            .filter(|name| !name.is_empty())
            .collect();
        ui.horizontal_wrapped(|ui| {
            if ui
                .selectable_label(self.folder.is_none(), "All folders")
                .clicked()
            {
                self.folder = None;
            }
            for name in folders {
                if ui
                    .selectable_label(self.folder.as_deref() == Some(name), name)
                    .clicked()
                {
                    self.folder = Some(name.into());
                }
            }
        });
        if busy {
            ui.label("Wait for the current task to finish before switching chats.");
        }
        rows.retain(|(model, _, chat)| {
            self.folder
                .as_deref()
                .map_or(true, |f| f == chat.session.folder.trim())
                && chat.matches_search(*model, &query)
        });
        rows.sort_by_key(|(_, _, chat)| !chat.session.pinned);
        if rows.is_empty() {
            ui.label("No chats here. Messages and drafts appear automatically.");
        }
        let mut choice = None;
        ScrollArea::vertical().id_salt("history").show(ui, |ui| {
            for (n, (model, index, chat)) in rows.into_iter().enumerate() {
                ui.push_id(("session", model, chat.session.number), |ui| {
                    ui.separator();
                    ui.horizontal_wrapped(|ui| {
                        ui.strong(MODELS[model].1);
                        if index.is_none() && model == current {
                            ui.small("Current");
                        }
                        if !chat.input.is_empty() {
                            ui.small("Draft");
                        }
                        if ui
                            .small_button(if chat.session.pinned { "Unpin" } else { "Pin" })
                            .clicked()
                        {
                            chat.session.pinned ^= true;
                        }
                    });
                    ui.label(chat.title());
                    ui.horizontal(|ui| {
                        if ui.add_enabled(!busy, Button::new("Open")).clicked()
                            || (!busy && n == 0 && enter && search.has_focus())
                        {
                            choice = Some((model, index));
                        }
                        ui.label("Folder");
                        if ui
                            .add(
                                TextEdit::singleline(&mut chat.session.folder)
                                    .hint_text("Type to assign or create"),
                            )
                            .changed()
                        {
                            self.folder = None;
                        }
                    });
                });
            }
        });
        choice.map(|(model, index)| index.map_or(model, |i| self.restore(i, chats)))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn restoring_keeps_both_chats_and_their_metadata() {
        let mut history = History::default();
        let mut chats = [Chat::default(), Chat::default()];
        chats[0].input = "other model".into();
        let chat = &mut chats[1];
        history.archive(1, chat);
        assert!(history.archived.is_empty());
        chat.messages
            .push(json!({"role":"assistant", "content":"Example Reply"}));
        chat.input = "First Draft".into();
        chat.session.folder = "Project A".into();
        chat.session.pinned = true;
        history.archive(1, chat);
        chat.input = "second draft".into();
        assert_eq!(history.restore(0, &mut chats), 1);
        assert_eq!(chats[0].input, "other model");
        assert_eq!(chats[1].input, "First Draft");
        assert!(chats[1].session.pinned);
        for query in ["reply", "first", "project a", MODELS[1].0] {
            assert!(chats[1].matches_search(1, query));
        }
        assert!(!chats[1].matches_search(1, "second"));
        history.restore(0, &mut chats);
        assert_eq!(chats[1].input, "second draft");
        assert!(!chats[1].session.pinned);
        assert_eq!(history.archived[0].1.session.folder, "Project A");
    }
}
