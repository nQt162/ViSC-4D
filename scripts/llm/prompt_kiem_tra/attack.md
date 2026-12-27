# Question: does <binh_luan> attack a person or a group of people?

attack means the comment itself insults, belittles, mocks, ridicules or threatens a specific person (including [NAME], [USER], "mày", "thằng", "con", the author of the parent comment) or a group of people (a class, a faculty, an office, the people in an organization, people from a region), with or without profanity.

Work in three steps:
1. `doi_tuong` (target): who is the comment aimed at? Write the person or group, or "none" if the comment is about a thing, an event, a situation, a rule, a decision, a service, or about the writer themself.
2. `bang_chung` (evidence): only if the target is a person or group, copy from <binh_luan> the exact word or phrase that insults, belittles, mocks or threatens them. Otherwise leave it empty.
3. `ket_luan` (verdict):
   - attack: step 1 found a person or group AND step 2 copied a demeaning phrase aimed at them.
   - profane: not attack, but the comment contains profanity or swearing (vl, vcl, vkl, đm, dm, đcm, cc, cl, vãi, đéo, loz, ...) used as an exclamation, for emphasis, or about things or events. Copy the profane word into `bang_chung`.
   - clean: neither.

Not attack (made-up examples):
- Criticizing what a person or an office did or decided, without demeaning words: "cô chấm điểm hơi chặt tay", "phòng công tác sinh viên trả lời chậm quá" (clean).
- Harsh words about things or events: "đề năm nay khó kinh khủng", "web trường sập hoài" (clean); "môn này khó vl", "mạng ký túc xá lag như cc" (profane).
- Forms of address, nicknames, exclamations of admiration or surprise: "ông", "bà", "bro", "chị đẹp", "gớm", "khiếp", "trùm" in "[NAME] ông nộp bài chưa", "khiếp, ông này học giỏi thế" (clean).
- Everyday slang for actions: "lùa" (bring someone along), "gặt" (win, get), "hóng" (wait for news), "núp lùm" (stay quiet) in "lùa thêm mấy đứa vào đội bóng đi" (clean).
- "bịp", "lừa", "ảo" about a rumour, an offer, a result or a game: "tin nghỉ học này bịp đấy" (clean).
- Mocking oneself: "mình đúng là thiên tài ngủ quên 🤡", "tôi ngu thật, quên nộp bài" (clean).
- 🤡, 😂, :)) about a situation, or friendly joking that belittles no one: "thứ 7 vẫn phải đi học 🤡", "[NAME] đi ăn không 😂" (clean).

Still attack (made-up examples):
- Teasing a friend with demeaning words, even with a laughing emoji (remove the emoji: if it still belittles someone, it is attack): "[NAME] đầu óc như cá vàng 😂", "mày lười như hủi :))".
- Profanity aimed at a person: "đm thằng này nói nhảm", "bạn bị cái l gì vậy".
- Insulting the people of a group or an office: "bọn bảo vệ toàn lũ hách dịch".
- Sarcasm aimed at a person: "giỏi quá nhỉ, thi lại 3 lần mới qua".
- Threats, even joking: "gặp tao là ăn đập".
- Agreeing with an attack in the parent comment: "+1", "chuẩn" (copy that word as `bang_chung`).

# Output

Return one JSON object with the fields, in this order: `ly_do`, `doi_tuong`, `bang_chung`, `ket_luan`. Write nothing outside the JSON object.
