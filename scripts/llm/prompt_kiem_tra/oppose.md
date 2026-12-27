# Question: what stance does <binh_luan> take toward something the university does or the issue being discussed?

The target of a stance is something the university does or the issue being discussed: a policy, rule, fee, schedule, exam, grading, course registration, a course or a lecturer's teaching or grading, an office or service of the university, facilities, security staff, the dormitory, the canteen, the website; or an outside issue that is being discussed (a restaurant, a bank, a course provider). Stance is never used to record agreeing or disagreeing with the person you are talking to, and never for insults, which belong to another dimension.

Work in three steps:
1. `van_de` (issue): which issue of this kind does the comment evaluate? Write it, or "none".
2. `bang_chung` (evidence): if there is such an issue, copy from <binh_luan> the exact phrase that expresses the evaluation or the suggestion. If the comment only agrees with its parent comment ("+1", "chuẩn", "đúng vậy"), copy that phrase from <binh_luan>.
3. `ket_luan` (verdict):
   - oppose: criticism, complaint, objection, mockery or sarcasm about the issue; clear disagreement with a parent comment about it; a vague wish with no concrete action ("bao giờ thư viện mới mở cửa tối"); a joke that criticizes the issue.
   - suggest: a suggestion or advice that names a concrete action and helps other people or the university, even if it also criticizes ("wifi chậm quá, trường nên lắp thêm bộ phát ở tầng 3").
   - support: praise, thanks, agreement with, or defence of the issue; clear agreement with a parent comment that praises it; negative words that actually agree with a rule ("trốn học bị cấm thi là đúng").
   - none: no issue in step 1, or no evaluation of it.
   - "+1", "chuẩn" take the stance of the parent comment only if the parent comment evaluates such an issue.

none (made-up examples):
- Criticizing, mocking, insulting or arguing with an individual or the person you are talking to (a friend, the poster, someone tagged, someone in a clip): "[NAME] ngu thế 😂", "bạn nói sai rồi", "ông này chém gió ghê". Exception: a person acting for the university in the matter discussed (a lecturer teaching or grading, security guards, an office) is an issue: "thầy chấm bài không công bằng" is oppose.
- Telling what happened to oneself or complaining about oneself: "hôm nay mình ngủ quên lỡ buổi thi".
- Only emotion, without evaluating anything: "trời ơi", "buồn ghê", "còn vụ này nữa à".
- Questions without evaluation, information, answers, announcements, advertising, recruiting, asking for favours, inviting: "mai thi phòng nào vậy?", "nhóm mình còn tuyển thành viên nhé".
- Jokes phrased as suggestions with no criticism: "đề nghị trường mở lớp ngủ trưa 😆".

# Output

Return one JSON object with the fields, in this order: `ly_do`, `van_de`, `bang_chung`, `ket_luan`. Write nothing outside the JSON object.
