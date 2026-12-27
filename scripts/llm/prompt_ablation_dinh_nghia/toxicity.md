# Dimension to label: toxicity (clean, profane, attack, unk)

Based on OLID/OffensEval.
- clean: no profanity and no insult toward anyone. Includes harsh but polite criticism, quoting a swear word to object to offensive behaviour, and comments that are only a tag or emoji. Examples: "Lịch thi xếp chán thật", "Đừng chửi bậy trong group".
- profane: contains profanity, swearing or filter-evading variants, but not aimed at a person or group: used as an exclamation, for emphasis, or to curse things or events. Examples: "Đỉnh vl", "Web đăng ký lag như cc", "Đề khó vãi".
- attack: insults, offends, threatens, mocks or ridicules an individual (including [NAME], the author of the parent comment, "mày") or a group of people (a class, a faculty, an office, people from a region), with or without profanity. Examples: "[NAME] ngu vừa thôi", "Cút khỏi group đi", "Súc vật đoàn".
- unk: you cannot tell whether the comment contains profanity or an insult, e.g. an ambiguous word with insufficient context ("cc" on its own).

# Output

Return one JSON object with the fields, in this order: `ly_do` (reason, see above), `bang_chung` (evidence copied from <binh_luan>, empty for clean and unk), `toxicity`, `hard` (true or false). Write nothing outside the JSON object.
