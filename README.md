# 三角洲子弹看盘（国服）

《三角洲行动》国服交易行子弹价格看盘，浏览器版单文件，配合 GitHub Pages 使用。

- 数据源：[Orzice 三角洲数据帝 · 子弹实时价格](https://orzice.com/v/ammo)（第三方数据，可能延迟，下单以游戏内交易行为准）
- 功能：置顶北京时间、倒卖机会榜（跌幅+企稳评分、回升 7/30 日价扣 5% 手续费净利）、全部子弹列表（每发价+30 发组价、今日/3/7/30 日涨跌、搜索/口径筛选/排序）、利润计算器、自选盯价（localStorage）
- 涨幅用价格反算校验，不一致处修正并标注「已校正」；异常值标注且不进机会榜
- 数据管线：GitHub Actions 定时任务（`.github/workflows/update-data.yml`，约每 30 分钟 + 手动触发）运行 `scripts/fetch_ammo.py`（Python 标准库）抓取 Orzice 分页，解析校验后写入同源 `data.json` 并在变化时提交；抓取不足 50 条时任务失败且不覆盖旧数据。页面优先读取 `data.json`（顶部标注北京时间抓取时间，价格最多约延迟 30 分钟），缺失/无效时才兜底浏览器直连/公开 CORS 代理抓取（每条通道 8 秒超时），仍失败则明示并显示上次缓存（标注过期），不编造数据。公开仓库的定时任务可能被 GitHub 延迟，以页面标注的数据时间为准

## 发布到 GitHub Pages

仓库 Settings → Pages → Source 选 Deploy from a branch，Branch 选 `main`、文件夹 `/ (root)`，保存后访问 `https://<用户名>.github.io/<仓库名>/`。
