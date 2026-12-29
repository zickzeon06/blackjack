# TRUMP 21 牌面制作

在游戏主菜单打开“图鉴”即可逐张查看临时王牌。所有牌使用同一份正面图，手牌、悬停预览、图鉴和 3D 出牌都会同步更新。

## 画布

- **数字牌和牌背为 5 ∶ 7**。现有 SVG 为 600 × 840，数字母版可用 1200 × 1680。左上角保留小数字，叠放时也能辨认。纸纹和细边框属于牌面，投影和倾斜由程序完成。
- **王牌为 1 ∶ 1**。现有 SVG 为 600 × 600，建议使用 1200 × 1200 母版。抽一至抽十一采用紫色底、单个大数字与向下箭头，目标 17、24、27 采用蓝色底、双位数字与环形准星。其他牌只画图案和边框，卡名、稀有度和效果通过悬停查看。满手 25 张时可缩至约 44 × 44，设计时先检查小尺寸轮廓。**稀有度只靠边框区分**：普通为黑色细框（6 单位）、强力为银色中框（12 单位）、稀有为金色粗框（16 单位）并加一圈亮色内环和四角菱形；宽度按 300 单位画布计，缩到 44 × 44 时 14 单位约 2 像素。底部 1、2、3 颗宝石分别表示普通、强力、稀有。
- [素材目录](../public/themes/arcana/) 内的 `1.svg` 至 `11.svg` 是数字牌，`back.svg` 是牌背。灰石桌面使用独立纹理 `stone.png`。下面的脚本只生成牌面。

## 先替换一张试试

将自己的护盾一放到 `public/themes/my-art/shield.webp`，然后在 [themes.json](../public/themes.json) 中把 `arcana` 的 `faces` 改为下面的内容。保留 `folder` 为 `arcana`，没有配置的牌继续使用现有 SVG。边框和宝石属于牌面的一部分，自定义牌面需要自己画，程序不会再加。

```json
{ "shield": "/themes/my-art/shield.webp" }
```

保存并刷新本地游戏，选择星盘石阵，在图鉴里点开护盾一。也可以直接替换同名 SVG。若要保留旧主题，复制整段主题配置，改用新的键和显示名称。制作完成后重新运行 `npm run build` 更新发布文件。

原始 PSD、Blender 文件请保存在 `public/` 目录之外。以后可在渲染层引入独立 GLB 模型。当前版本接受二维贴图。需要重新导出临时素材时可执行 `node --experimental-strip-types tools/arcana.mjs .qa/new-art`，输出路径请使用空目录。

## 王牌文件名

| 名称 | 稀有度 | 配置键 | 当前图案 |
| --- | --- | --- | --- |
| 加一摸牌 | 普通 | `one_up` | [one_up.svg](../public/themes/arcana/one_up.svg) |
| 加二摸牌 | 强力 | `two_up` | [two_up.svg](../public/themes/arcana/two_up.svg) |
| 加二破牌 | 强力 | `two_up_plus` | [two_up_plus.svg](../public/themes/arcana/two_up_plus.svg) |
| 抽一 | 强力 | `one_card` | [one_card.svg](../public/themes/arcana/one_card.svg) |
| 抽二 | 强力 | `two_card` | [two_card.svg](../public/themes/arcana/two_card.svg) |
| 抽三 | 强力 | `three_card` | [three_card.svg](../public/themes/arcana/three_card.svg) |
| 抽四 | 强力 | `four_card` | [four_card.svg](../public/themes/arcana/four_card.svg) |
| 抽五 | 强力 | `five_card` | [five_card.svg](../public/themes/arcana/five_card.svg) |
| 抽六 | 强力 | `six_card` | [six_card.svg](../public/themes/arcana/six_card.svg) |
| 抽七 | 强力 | `seven_card` | [seven_card.svg](../public/themes/arcana/seven_card.svg) |
| 抽八 | 强力 | `eight_card` | [eight_card.svg](../public/themes/arcana/eight_card.svg) |
| 抽九 | 强力 | `nine_card` | [nine_card.svg](../public/themes/arcana/nine_card.svg) |
| 抽十 | 强力 | `ten_card` | [ten_card.svg](../public/themes/arcana/ten_card.svg) |
| 抽十一 | 强力 | `eleven_card` | [eleven_card.svg](../public/themes/arcana/eleven_card.svg) |
| 拆牌 | 普通 | `remove` | [remove.svg](../public/themes/arcana/remove.svg) |
| 回牌 | 普通 | `return` | [return.svg](../public/themes/arcana/return.svg) |
| 交换 | 普通 | `exchange` | [exchange.svg](../public/themes/arcana/exchange.svg) |
| 换弹 | 强力 | `trump_switch` | [trump_switch.svg](../public/themes/arcana/trump_switch.svg) |
| 补充弹药 | 稀有 | `trump_switch_plus` | [trump_switch_plus.svg](../public/themes/arcana/trump_switch_plus.svg) |
| 护盾一 | 普通 | `shield` | [shield.svg](../public/themes/arcana/shield.svg) |
| 护盾二 | 强力 | `shield_plus` | [shield_plus.svg](../public/themes/arcana/shield_plus.svg) |
| 破坏 | 普通 | `destroy` | [destroy.svg](../public/themes/arcana/destroy.svg) |
| 全破坏 | 稀有 | `destroy_plus` | [destroy_plus.svg](../public/themes/arcana/destroy_plus.svg) |
| 完美抽牌 | 强力 | `perfect_draw` | [perfect_draw.svg](../public/themes/arcana/perfect_draw.svg) |
| 助敌抽牌 | 稀有 | `love_your_enemy` | [love_your_enemy.svg](../public/themes/arcana/love_your_enemy.svg) |
| 完美加伤 | 稀有 | `perfect_draw_plus` | [perfect_draw_plus.svg](../public/themes/arcana/perfect_draw_plus.svg) |
| 终极抽牌 | 稀有 | `ultimate_draw` | [ultimate_draw.svg](../public/themes/arcana/ultimate_draw.svg) |
| 目标十七 | 强力 | `go_for_17` | [go_for_17.svg](../public/themes/arcana/go_for_17.svg) |
| 目标二四 | 强力 | `go_for_24` | [go_for_24.svg](../public/themes/arcana/go_for_24.svg) |
| 目标二七 | 强力 | `go_for_27` | [go_for_27.svg](../public/themes/arcana/go_for_27.svg) |
| 换暗牌 | 强力 | `swap_hidden` | [swap_hidden.svg](../public/themes/arcana/swap_hidden.svg) |
