# Dimension to label: topic (academics, facilities, administration, student_life, unk)

Topics:
- academics: courses, lecturers in their teaching role, majors and study programmes, exams, course grades, materials, textbooks, exam papers, assignments, English within the programme.
- facilities: classrooms, computer labs, equipment, wifi, library, canteen, parking, campuses, dormitory. Everything about the dormitory, including dormitory registration, is facilities.
- administration: admissions, admission scores, cut-off scores, choosing a university; tuition, scholarships; course registration, changing classes; procedures, paperwork, regulations, graduation requirements, graduation review; the student portal. Example: "27,5 A00 năm nay liệu đủ đỗ công nghệ thông tin ptit không ạ?".
- student_life: extracurricular activities, events, clubs, the Youth Union (Đoàn), conduct scores (điểm rèn luyện), internships, jobs; everyday student life (rented rooms, buying and selling, money, food, games, dating, teasing each other); stress, mental health; general feelings about the university.
- unk: the comment has no words besides tags, emoji and laughter, or is unintelligible. Examples: "[USER] vào xem", "Hahaha", "[NAME] 😳😳😳".

# Output

Return one JSON object with the fields, in this order: `ly_do` (reason, see above), `topic`, `hard` (true or false). Write nothing outside the JSON object.
