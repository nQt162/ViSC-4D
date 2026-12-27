# Dimension to label: emotion (multi-label: joy, sadness, anger, fear, surprise, neutral, unk)

Basic emotions as in UIT-VSMEC; multi-label annotation as in GoEmotions.
- joy: happiness, excitement, amusement, pride, humour, teasing, satisfaction ("Qua môn rồi 🥳", "Hài vl =)))").
- sadness: sadness, discouragement, disappointment, regret, tiredness ("Lại trượt môn này lần 2 😭").
- anger (includes disgust): annoyance, frustration, outrage, irritation, contempt ("Ức chế cái lịch thi", "Làm ăn kiểu gì vậy 😡").
- fear: worry, stress, fright, pressure, confusion ("Mai thi rồi mà chưa học gì lo quá").
- surprise: surprise, shock, disbelief ("Sốc thật, điểm cao vậy", "Trời ơi thật hả").
- neutral: no emotional signal: questions and answers, information, announcements, tags, advertising, plain evaluations ("Mai học phòng nào vậy?", "Cô [NAME] dạy hay nhé").
- unk: emotion cannot be determined: only an unclear emoji, unintelligible text ("🙂🙂", "?").

How to record: `emotion_1` is the main, clearest emotion. `emotion_2` is the list of the other emotions, ordered from clearest to least clear; if there is only one emotion, leave the list empty. `neutral` and `unk` never go with another label (then emotion_2 is empty), and emotion_2 never repeats emotion_1.

# Output

Return one JSON object with the fields, in this order: `ly_do` (reason, see above), `emotion_1`, `emotion_2` (a list, may be empty), `hard` (true or false). Write nothing outside the JSON object.
