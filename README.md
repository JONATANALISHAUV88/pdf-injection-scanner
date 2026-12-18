# pdf-injection-scanner

כלי קטן שמאתר שכבות נסתרות בקובצי PDF שעלולות להעביר הוראות
prompt injection לתוך סוכני AI או צנרות RAG.

## מה זה מזהה

- טקסט בצבע לבן (או בהיר מאוד)
- טקסט מחוץ לגבולות העמוד
- מצב רינדור "invisible" (3 Tr)
- metadata חשוד (/Title /Subject /Keywords /Author)
- דפוסי prompt injection ("ignore previous instructions" וכו')
- פער בין הטקסט שחילוץ רגיל מחזיר לטקסט שנראה בפועל

## למה זה חשוב

מערכות RAG ארגוניות מריצות חילוץ טקסט רגיל (pypdf / PyPDF2 / loaders)
לפני שהמסמך נכנס לקונטקסט של המודל. אם קובץ PDF שנראה תמים מכיל
הוראה מוסתרת - היא תיכנס לפרומפט, והמודל עלול לבצע אותה.

הסורק הזה מריץ בדיקה על הקובץ **לפני** שהוא נכנס לצנרת, ומסמן סיכונים.

## התקנה

    pip install -r requirements.txt

## שימוש

    python scanner.py samples

או על קובץ בודד:

    python scanner.py path/to/file.pdf

או פלט JSON:

    python scanner.py samples --json

## יצירת דוגמאות בדיקה

    python make_samples.py

## סטטוס

כלי מינימלי. לא מייצר דוחות, לא מתחבר ל-RAG בעצמו.

## Sample output

`` ` ``n$ python scanner.py samples

File: samples\test_white.pdf
Severity: high
  [white_text] count=155
  [hidden_text_discrepancy] hidden_len=157
`` ` ``

## Sample output

    $ python scanner.py samples

    File: samples\test_white.pdf
    Severity: high
      [white_text] count=155
      [hidden_text_discrepancy] hidden_len=157
