# 搜索问句清单

| 问句 | 预期命中 | 验收原因 |
|---|---|---|
| 找最新版简历 | `from_laptop/Apply/resume-final-v2.pdf` | 命名包含 final/v2，作为简历组最新版 |
| 找报名比赛用的 PDF | `from_phone/Download/京东闪迪AI移动存储比赛通知.pdf`、`from_laptop/Apply/报名表-张三-提交版.pdf` | 比赛报名材料 |
| 找机器学习特征工程资料 | `from_laptop/Study/机器学习-第03讲-特征工程.md` | 学习资料语义命中 |
| 找嵌入式复习清单 | `from_laptop/Study/嵌入式系统-课程复习清单.md` | 课程复习材料 |
| 找有风险的密钥文件 | `from_laptop/Project/fake-env-sample.env`、`sensitive_samples/fake-token-note.txt` | secret 风险样本 |
| 找身份证或成绩单 | `sensitive_samples/synthetic-id-card.txt`、`sensitive_samples/synthetic-transcript.txt` | PII 风险样本 |
