# 写字为什么变成了抱膝

原图中，一个人侧身坐在椅子上，低头在桌前写字，右手握笔，左手按纸。桌面挡住了小腿。第一次把识别结果送进图生图后，画面变成了坐在床上抱膝看镜头。

## 先把模型实际收到的词读一遍

旧动作词节选如下。

```text
(sitting:1.3), face turned toward viewer, left hand free, right hand free,
left thigh at right angle to the torso, right thigh at right angle to the torso
```

“躯干与大腿成直角”缺少画面方向。坐在椅子上和把腿收向胸口都可能满足部分角度关系。看不见手中物品时，主动写“空手”还会与写字冲突。再检查场景模板，卧室或床铺的默认词也可能把画面带偏。首次失败的完整场景输入没有留证，无法把结果归因于其中一个词。

修改后，采用道具建议得到以下动作词。为方便阅读做了换行。

```text
(sitting on chair, thighs horizontal pointing forward, shins vertical, feet flat on floor:1.3),
side profile, head bowed looking down,
left upper arm angled slightly away from the body, left elbow bent, left forearm reaching forward,
right upper arm angled slightly away from the body, right elbow slightly bent, right forearm reaching forward,
holding a pen and writing at a desk
```

最后一行由人确认后追加。左右手分工、纸张位置如果对构图重要，可以核对原图后手动补上。上面两段是提示词对照，后续换人又改了蒙版与合成，不能据此单独量化提示词的贡献。

## 坐姿要分清看见了什么、推断了什么

骨架由 [RTMLib / RTMPose](https://github.com/Tau-J/rtmlib) 提供。用髋中心作原点，肩中心到髋中心的距离作长度单位，图像向下为正。下面是这一版二维规则的起点，适合先在自己的构图上检查。

| 可见情况 | 这版的处理 |
| --- | --- |
| 躯干接近直立，大腿大致水平，膝和踝都可靠 | 要求躯干偏离竖直小于 40°，大腿和躯干夹角在 62° 到 118°，可测膝角在 60° 到 120°。检查踝在膝下，小腿水平位移至多为向下位移的 48%。通过后给出椅坐措辞 |
| 桌面挡住脚踝 | 要求两条大腿投影近水平且同向，肩宽投影小于躯干长的 0.45，两前臂在髋上方朝同一侧前伸。满足时提示椅坐，并标出小腿和脚的描述属于建议 |
| 只有部分坐姿证据 | 保留 `sitting` 和可见腿部方向。无法分类时输出躯干倾角并提醒复核 |
| 两腿伸直 | 分开检查腿朝前伸还是向下落，结合髋旁支撑与躯干位置。仅凭膝盖伸直就写 `standing` 容易出错 |

原图两踝分数约 0.18、0.19，低于 0.30 可见阈值，膝角无法测量。两侧大腿与躯干的夹角约 90.6°、95.2°，躯干前倾约 18.6°，肩宽投影为躯干长的 0.39。这里走的是遮挡分支。**无法从这张图证明双脚确实平放在地面。**

朝向另看鼻尖、眼睛和耳朵。原图鼻尖约在 (720, 368)，相对双眼中点 (732, 342) 与双耳中点 (782, 343) 都偏左、偏下。侧脸时眼间距被压缩，耳到鼻的斜率提供了额外线索。关键点不足时省略朝向。正脸的对称程度只能估计头朝哪里，精确视线还要核对瞳孔。

## WD14 适合给什么建议

单图使用 [SmilingWolf 的 wd-swinv2-tagger-v3](https://huggingface.co/SmilingWolf/wd-swinv2-tagger-v3)。保留完整画面，居中补白成方形，缩至 448 × 448，输入为 BGR float32，范围 0 到 255。按同一版标签表读取 general 类别，ONNX Runtime 仅用 CPU。下表为本图原始分数四舍五入到三位，仅用于比较标签，不能当作识别准确率。

| 标签 | 分数 | 对提示词的影响 |
| --- | ---: | --- |
| `sitting` | 0.908 | 支持坐姿 |
| `holding_pen` | 0.770 | 支持握笔，未提供左右手归属 |
| `writing` | 0.715 | 支持书写 |
| `pen` | 0.715 | 单独出现只能说明有笔 |
| `chair` | 0.595 | 动作已有椅子时去重 |
| `desk` / `table` | 0.527 / 0.451 | 同时命中时选 desk |
| `looking_down` | 0.512 | 可以辅助核对低头 |
| `paper` | 0.245 | 低于本例 0.35 阈值，未自动追加 |
| `from_side` / `profile` | 0.056 / 0.004 | 漏掉了侧脸，保留骨架方向判断 |

[补词脚本](../examples/props.py)只演示单人写字。换成自己的分数，试着依次删掉 `writing`、`holding_pen`。多人照片中的全图标签无法指明谁拿着笔，示例会跳过。骨架拒识时也跳过，保留其他可复制段落。标签和权重用于支持相应语法的图片流程，给 Wan 的动作描述单独改成无权重自然语言。

## 如何验收

记录每张图的预期状态、必须出现的动作、必须省略的冲突词。这里 5 张测试图符合预期 5/5，旧例 7/7，其中有裁切拒识、多人重叠部分识别。旧例中两张伸腿坐姿由站立改判为坐姿。这些计数覆盖的是已知样例，不能外推到其他角度或画风。

类似工作可以从 [PoseScript 的三维姿势描述](https://github.com/naver/posescript) 和 [ComfyUI 的 WD14 标签节点](https://github.com/pythongosssss/ComfyUI-WD14-Tagger) 了解。本文的二维规则和补词例子可以单独试用。

[回到目录](../README.md) · [下一篇，换人时保护视线和手势](masks.md)
