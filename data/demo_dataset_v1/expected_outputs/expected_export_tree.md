# 预期导出目录

```text
exports/demo-2026-05-23-001/
  学习资料/
    机器学习-第03讲-特征工程.md
    嵌入式系统-课程复习清单.md
    课程通知.pdf
  比赛报名/
    京东闪迪AI移动存储比赛通知.pdf
    简历/resume-final-v2.pdf
    报名表/报名表-张三-提交版.pdf
    截图/Screenshot_2026-05-18_报名页面.svg
  隐私区/
    待确认/
      synthetic-id-card.txt
      synthetic-transcript.txt
      fake-contact-list.csv
      fake-token-note.txt
      fake-env-sample.env
  照片精选/
    campus_activity_001.svg
    campus_activity_002_near.svg
  待清理/
    重复文件/
      课程通知-copy.pdf
      resume-final-copy.pdf
  .sandisk_ai/
    manifest.json
  迁移清单.md
```

## 验收点

- 简历组只推荐 `resume-final-v2.pdf`。
- 报名表组只推荐 `报名表-张三-提交版.pdf`。
- 合成敏感样本进入 `隐私区/待确认/`。
- 重复副本进入 `待清理/重复文件/`。
- 学习资料和比赛报名材料分开导出。
