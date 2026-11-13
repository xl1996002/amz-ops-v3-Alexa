# 取数手册：Sorftime MCP 调用参数、字段口径与实测陷阱

> 这是第 1 步「取数与诊断」的工具层参考。**每个数字都必须能追到下面某一次调用**，追不到就不写。

---

## 零、第五版第零章的十步协议（照这个顺序跑）

第五版把取数从「按需抓几个数」升级为**固定十步 + 固定摘要格式**。下面的「工具 → 用途」对应表是原文 0.1 的落地版；
本文件第二节之后的实测坑是**原文没有的**，两者叠加使用。

| 步 | 工具 | 调用目的 | 返回什么 | 用在哪 |
|---|---|---|---|---|
| 1 | `product_search_from_name` / `product_search` | 找 Top 5–10 竞品 | ASIN + 标题 + 价格 + 销量 + 评分 | 划竞品范围，给后面提供 ASIN 输入 |
| 2 | `product_content`（逐个竞品） | 拆竞品 Listing 结构 | 五点原文 + **属性表字段** + **Buyer Focus 评分** + A+ 图结构 | ① 属性表完整度对比 ② 买家关注维度权重 ③ 找出竞品模糊表述 = 信息缺口 |
| 3 | `product_customers_say` | 拿 AI 总结的买家共识 | 正面共识 + 负面共识 + 关注维度 | **负面共识 = Rufus 最可能被问的问题**，必须在文案里用事实覆盖 |
| 4 | `product_reviews`（`Negative`） | 差评原文 | 内容 + 评分 + 时间 | 差评高频抱怨 → 五点排序 |
| 5 | `product_detail` | 竞品基础信息 | 标题/品牌/价格/评分/销量/类目/上架日 | 判断竞品靠低价、高评分还是销量积累 |
| 6 | `product_traffic_terms` | 反查竞品流量词 | 近 30 天进前 3 页的词 | **覆盖缺口**：竞品有你没有 = AI 搜索时可能漏你 |
| 7 | `keyword_extends` | 挖长尾衍生词 | 长尾词 + 搜索量 | 长尾词 = 买家具体提问的自然表述，直接进五点和描述 |
| 8 | `keyword_detail` | 单词量化 | 搜索量 + CPC + 90 天转化 + Top3 垄断度 + 首页结构 | **决定词放哪**：低 CPC 高转化 → 标题/Highlights；高 CPC 低转化 → ST |
| 9 | `category_keywords` | 类目核心词 | 核心词列表 | 打底词库，保证类目必覆盖词不遗漏 |
| 10 | `keyword_list` | 实时飙升榜 | 周搜索量排名 | 抓时效需求，场景词跟上趋势 |

**站点参数**：`GB`(英) / `DE` / `FR` / `US`。**限制**：同一查询只给 TOP 2K，按排名/BSR/搜索量/销量分段取。

### 0.2 摘要必须按这个格式出（不要自创结构）

```
【Sorftime 数据摘要】
竞品 ASIN 清单：
竞品属性表覆盖对比：属性字段 | 竞品1 | 竞品2 | 竞品3 | 本产品（待填）
Buyer Focus 评分：[维度1 权重] | [维度2 权重] | ...
Customers Say 负面共识：（= AI 购物助手最可能被问到的问题）
差评高频痛点 TOP 5
竞品流量词缺口
关键词量化数据（Top 20）：关键词 | 月搜索量 | CPC | 90天转化率 | Top3品牌垄断度 | 建议分配去向
飙升词 TOP 10
```

### 0.3 抓不到怎么办（原文强制）

1. 先向用户确认是否提供竞品 ASIN 或关键词；
2. 用户选择跳过 → 沿用基于产品资料的建词流程，并在输出开头写明
   「**未使用 Sorftime 数据，关键词策略基于经验推断**」；
3. **不可跳过产品分析直接写文案**；
4. 没验证的数字标「未验证」，不许凭印象补全。

> 关于 `Buyer Focus 评分`：第五版多处引用但没定义口径。按 `product_content` 实际返回取用；取不到就写 `待补充`，
> **不自己归一权重、不编百分比**。

---

## 一、工具参数逐个对（原文没写的入参细节）

| # | 工具 | 入参 | 拿什么 | 用在哪一步 |
|---|---|---|---|---|
| 1 | `product_detail` | `asin`, `amz_site` | 品类路径、价格、评分、评论数、月销、上架日、变体数、卖家、配送方式、尺寸重量 | 锁身份 |
| 2 | `product_content` | `asin`, `amz_site` | 标题、五点、描述、A+、视频有无 | 内容资产基线 |
| 3 | `product_traffic_terms` | `asin`, `amz_site`, `page` | 该 ASIN **实际吃到**的词 + 自然位 + 搜索量 + 点击份额 | 自然位现状 |
| 4 | `category_report` | `node_id`, `amz_site` | Top100 月销量/销售额/均价/极值/CVR/退货率/在架天数/三层集中度 | 类目大盘 |
| 5 | `category_keywords` | `node_id`, `amz_site`, `page` | 类目 Top 词表（宽度） | 词表全集 |
| 6 | `keyword_detail` | `keyword`, `keyword_support_site` | 月搜索、ABA 周排名、建议 CPC、旺季月份 | 单词价值 |
| 7 | `keyword_search_results` | `keyword`, `keyword_support_site`, `page`, `position_type` | 自然位/广告位的商品列表（价格、品牌、评分、月销、份额） | 竞品结构 |
| 8 | `product_variations` | `asin`, `amz_site` | 子体：价格、属性、库存、销量 | 变体价区间 |

**参数坑**：
- `amz_site` 与 `keyword_support_site` 是两个不同参数名，别混用；英国站是 **`GB`**，不是 `UK`。
- `keyword_search_results` 的 `position_type`：`0`=全部、`1`=仅自然位、`2`=仅广告位。**默认就是 1**，但显式写上更安全。
- `category_report` / `category_keywords` 的 `node_id` 必须从 `product_detail` 的类目路径里取最末级小类，不要用大类。

**三个词源的交叉分工**（不能只看一个）：
```
category_keywords  → 这个类目「有哪些词」（宽度）
keyword_detail     → 每个词「值多少钱、多难打」（CPC + ABA 排名）
product_traffic_terms → 这个 ASIN「已经在吃什么词、排第几」（现状）
```

---

## 二、八个实测数据陷阱（每条都踩过）

### 1. `profit` / `profit_rate` 不可信 —— 直接弃用
返回过「利润 34.14、利润率 85.37%」，但那是**成本按 0 计算**、只扣了佣金的结果。

→ **绝不引用这两个字段**。需要利润口径时用 `售价 × 佣金率` 反推，成本部分让用户给到岸价，拿不到就写成假设并标注。

### 2. `package_size_cm` / `weight_g` 经常为空
竞品链接上大量返回 `null`。

→ 尺寸与重量**只能来自产品实拍或供应商数据**。为空时不要用标题里的数字替代（标题常写错），标「待确认」。

### 3. `monthly_sales_volume` 是**父体级**
同一父体下的子变体会返回**完全相同的月销量**。

→ **绝不能把子变体的销量相加**，会翻倍。算份额时先按 `parent_asin` 去重。
→ 变量分析时只说「该父体月销 X」，不要说「这个颜色卖 X」。

### 4. `product_variations` 里子体 `SalesAmount` 常为 `-1`
`-1` 是**缺失**，不是「0 销量」。

→ 别用 `-1` 参与排序或求和；写「该子体销量未返回」。

### 5. `category_report` 的 `price` 最小值可能为 `0`
会把均价拉低，且 `min=0` 明显是异常数据。

→ 算均价时说明样本口径；`min=0` 要在文档里点出来，不要当成「类目有 0 元商品」。

### 6. `product_reviews` 负面评论经常返回 `No reviews found`
即使该 ASIN 有几十条评论、评分 4.9。

→ 拿不到负面明细时**不要编 VOC**。写「负面评论接口未返回明细」，VOC 部分改用 `product_customers_say` 或直接跳过。

### 7. 上架日期要自己算周数
`launch_date` 给的是日期，判断新品期要换算成周。

```bash
# 用命令算，不要目测
python3 -c "
from datetime import date
d = date(2026,6,2); t = date(2026,10,28)
print('上架周数:', round((t-d).days/7, 1))"
```

### 8. 竞品同形态判定不能只看标题


→ 判定含垫/不含垫、单件/套装、主体/配件，**必须看 `product_variations` 的属性名**，不能只看标题关键词。标题里没有 `with mat` 不代表该父体不带垫子体。

---

## 三、取数顺序（省调用次数）

```
product_detail                    ← 先定身份，拿到 node_id 与变体数
  ├─ category_report              ← 类目大盘一次够
  ├─ category_keywords            ← 1-2 页
  ├─ product_content              ← 内容资产
  ├─ product_traffic_terms        ← 1 页够
  └─ product_variations（仅当变体数 > 1）
keyword_detail                    ← 只对入选的 4-8 个重点词调，不要全词表都调
keyword_search_results            ← 核心词前 2 页
  └─ product_detail + product_variations ← 只对「筛完的同形态竞品」调，通常 5-8 个
```

一个 ASIN 的完整分析通常 **15-25 次调用**。超过 30 次说明在无差别抓取，先筛再抓。

---

## 四、每个数字要带出处

写进文档时，用这种格式：

数据记录须带来源工具、站点、日期和统计范围。

不写来源的数字，事后无法复核，等于没写。

