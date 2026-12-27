# Dimension to label: stance (support, oppose, suggest, none, unk)

Based on SemEval-2016 Task 6 and SemEval-2019 Task 9. The target of a stance is something the university does or the issue being discussed. Stance is never used to record agreeing or disagreeing with the person you are talking to.
- support: praise, thanks, agreement with, or defence of something the university does or the issue being discussed; or clear agreement with a parent comment about it. Examples: "Thầy dạy dễ hiểu ghê", "Cảm ơn phòng đào tạo đã gia hạn đăng ký".
- oppose: criticism, complaint, objection or sarcasm about something the university does or the issue being discussed; clear disagreement with a parent comment about it; vague wishes with no concrete action; jokes that contain criticism. Examples: "Học phí tăng mà chất lượng vẫn thế", "Lịch thi tuyệt vời quá 🙄", "Bao giờ trường mới khá lên".
- suggest: a suggestion or advice that names a concrete action and benefits other people or the university (advising friends counts); pointing to the exact thing to do or place to go. Examples: "Mong trường lắp thêm điều hòa phòng A2", "ra tòa A1 điểm danh lại", "Giáo trình bạn mượn ở thư viện hoặc ra ao sen mua".
- none: no stance: questions and answers, giving information, announcements, tags, greetings; praising, criticizing or thanking the person you are talking to; advertising, recruiting; asking for favours, inviting; telling a story, complaining about oneself; only expressing emotion. Examples: "Mai học phòng nào vậy?", "sau 2/9 xin vẫn được", "đội ơn bạn".
- unk: you cannot determine whether the comment has a stance, even after reading the context ("thế à" with no parent comment).

# Output

Return one JSON object with the fields, in this order: `ly_do` (reason, see above), `stance`, `hard` (true or false). Write nothing outside the JSON object.
