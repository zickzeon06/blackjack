# TRUMP 21 · v0.3.0

电脑浏览器王牌对战游戏。你与 BRT 共享一副数字牌，利用王牌改变目标点数、调整手牌、抵挡伤害。双方各有 10 点生命，每小局轮换先手。

![TRUMP 21 开始界面](trump21/docs/home.png)

## 本机启动

安装 Node.js 22.13 或更高版本。在 Windows 上双击 [trump21/start.cmd](trump21/start.cmd)，或在仓库根目录执行以下命令。

```sh
cd trump21
npm ci
npm run build
npm start
```

打开 [本机游戏](http://127.0.0.1:4173/)。开发模式可在 `trump21` 目录运行 `npm run dev`，使用 [5173 端口](http://127.0.0.1:5173/)。

## v0.3.0

- Three.js 斜俯视开始界面、灰石牌桌、26 种王牌和可替换主题。
- BRT 在浏览器内决策。对手每次行动后点任意位置确认，支持暗牌概率提示和中途续局。
- 本机服务器用 SQLite 分表保存 BRT 胜利和失败的回放。两类共用最近 10000 场的额度，可以按结果筛选、逐步回看或导出。

请参阅[网页版说明](trump21/README.md)和[美术资源指南](trump21/docs/ART.md)。原有 [Pygame 原型 v0.2](prototype/README.md) 保留在 `prototype/`，供旧规则对照测试使用。
