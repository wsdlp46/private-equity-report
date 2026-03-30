# 字段名清单

## 概览

本文档列出了私募投资报告生成器中所有必需的字段名，以及常见错误和注意事项。

**重要**：本文档是字段名的权威参考，任何字段名不一致的情况都应以本文档为准。

---

## financial_data.json 字段名清单

### 顶级必需字段

| 字段名 | 类型 | 必需 | 说明 | ❌ 常见错误 |
|--------|------|------|------|-----------|
| basic_info | object | ✅ | 公司基本信息 | ❌ 不要使用 company_basic_info |
| financial_data | object | ✅ | 财务指标数据 | ❌ 不要使用 financial_metrics |
| segment_data | object | ✅ | 分业务数据 | ❌ 不要使用 business_breakdown |
| shareholder_data | array | ✅ | 股东信息 | ❌ 不要使用 shareholder_info |
| data_metadata | object | ⭕ | 数据元数据（可选） | |

### basic_info 字段

| 字段名 | 类型 | 必需 | 说明 |
|--------|------|------|------|
| stock_code | string | ✅ | 股票代码（6位数字） |
| company_name | string | ✅ | 公司全称 |
| main_business | string | ✅ | 主营业务描述 |
| industry | string | ⭕ | 所属行业 |
| listing_date | string | ⭕ | 上市日期 |
| data_sources | array | ⭕ | 数据来源列表 |

### financial_data 字段

| 字段名 | 类型 | 必需 | 说明 | 年份要求 |
|--------|------|------|------|---------|
| revenue | object | ✅ | 营业收入 | 至少6年（3-4年历史+2-3年预测） |
| revenue_growth | object | ✅ | 营业收入增长率 | 与 revenue 年份一致 |
| cost | object | ✅ | 营业成本 | 至少6年 |
| gross_margin | object | ✅ | 毛利率 | 至少6年 |
| gross_margin_growth | object | ✅ | 毛利率增长率 | 与 gross_margin 年份一致 |
| net_profit | object | ✅ | 净利润 | 至少6年 |
| net_profit_growth | object | ✅ | 净利润增长率 | 与 net_profit 年份一致 |
| net_margin | object | ⭕ | 净利率 | 至少6年 |
| net_margin_growth | object | ⭕ | 净利率增长率 | 与 net_margin 年份一致 |

**年份格式规则**：
- 历史年份：直接用数字（如 2021, 2022, 2023）
- 预测年份：加 E 后缀（如 2024E, 2025E）
- 半年度数据：加 H1/H2 后缀（如 2024H1, 2024H2）

### segment_data 字段

**结构**：
```json
{
  "segments": [
    {
      "segment_name": "业务名称",
      "revenue": {...},
      "ratio": {...}
    }
  ]
}
```

| 字段名 | 类型 | 必需 | 说明 |
|--------|------|------|------|
| segments | array | ✅ | 业务板块数组 |
| segments[].segment_name | string | ✅ | 业务板块名称 |
| segments[].revenue | object | ✅ | 该业务收入（按年份） |
| segments[].ratio | object | ✅ | 收入占比（按年份） |
| segments[].cost | object | ⭕ | 该业务成本 |
| segments[].gross_margin | object | ⭕ | 该业务毛利率 |
| segments[].gross_margin_growth | object | ⭕ | 该业务毛利率增长率 |

### shareholder_data 字段

**结构**：
```json
[
  {
    "name": "股东名称",
    "shares": "持股数量",
    "ratio": "持股比例"
  }
]
```

| 字段名 | 类型 | 必需 | 说明 | ❌ 常见错误 |
|--------|------|------|------|-----------|
| name | string | ✅ | 股东名称 | ❌ 不要使用 shareholder_name |
| shares | string/int/float | ✅ | 持股数量 | ❌ 不要使用 shareholding_number |
| ratio | string/int/float | ✅ | 持股比例（%） | ❌ 不要使用 shareholding_ratio |

**shares 字段支持格式**：
- 字符串（推荐）：带千位分隔符，如 "96,121,275"
- 整数：不带分隔符，如 96121275
- 浮点数：如 96121275.0

**ratio 字段支持格式**：
- 百分比字符串（推荐）：如 "19.11%" 或 "19.11"
- 小数形式：如 0.1911（表示19.11%）
- 百分比数值：如 19.11（表示19.11%）

### valuation_data 字段

**重要**：估值数据为必需字段，在解析财报时必须同步采集。

| 字段名 | 类型 | 必需 | 说明 | 适用场景 |
|--------|------|------|------|---------|
| market_cap | string/float | ✅ | 当前市值（亿元） | 所有公司 |
| pe | string/float | ✅ | 市盈率（倍） | 盈利公司必需 |
| pb | string/float | ✅ | 市净率（倍） | 盈利公司必需 |
| ps | string/float | ✅ | 市销率（倍） | 亏损公司必需 |
| pcf | string/float | ✅ | 市现率（倍） | 亏损公司必需 |

**数据来源**：东方财富、同花顺、雪球等财经网站的个股估值页面
**采集时机**：在解析财报的同时采集，禁止在生成报告时才采集

---

## analysis_content.json 字段名清单

### 顶级字段

| 字段名 | 类型 | 必需 | 说明 | 报告章节 |
|--------|------|------|------|---------|
| basic_info_text | string | ✅ | 公司基本情况文本 | 一、公司基本情况 |
| financial_note | string | ⭕ | 财务数据说明文本 | 一、公司基本情况（表格下方） |
| financial_summary | string | ✅ | 财务数据点评文本（200字以内） | 一、公司基本情况（财务点评） |
| origin_story_text | string | ✅ | 公司股东变化关键事件文本 | 二、公司股东情况 |
| main_business_text | string | ✅ | 主营业务详细描述文本 | 三、主营业务 |
| company_points | array | ✅ | 公司要点数组（3-5个） | 四、公司要点 |
| customers_text | string | ✅ | 客户信息文本 | 五、公司客户 |
| competition_analysis | object | ✅ | 竞争对比分析对象 | 六、竞争对比分析 |
| investor_qa | array | ✅ | 投资者问答数组（3-5个） | 七、投资者关系问答 |
| risk_analysis | object | ✅ | 风险分析对象 | 八、风险分析 |
| ai_investment_advice | string | ✅ | 基于估值数据的投资建议文本 | 十、估值分析 |

### competition_analysis 字段

| 字段名 | 类型 | 必需 | 说明 |
|--------|------|------|------|
| dimensions | array | ✅ | 对比维度列表 |
| competitors | array | ✅ | 竞争对手数组 |
| analysis_text | string | ✅ | 竞争分析总结文本 |

### competitors[] 字段

| 字段名 | 类型 | 必需 | 说明 |
|--------|------|------|------|
| name | string | ✅ | 竞争对手名称 |
| metrics | object | ✅ | 竞争对手指标字典 |

### risk_analysis 字段

| 字段名 | 类型 | 必需 | 说明 |
|--------|------|------|------|
| risk_items | array | ✅ | 风险项数组（5-7个） |
| summary | string | ✅ | 综合评估总结文本 |

### risk_items[] 字段

| 字段名 | 类型 | 必需 | 说明 | 取值范围 |
|--------|------|------|------|---------|
| category | string | ✅ | 风险类别 | 市场风险、技术风险、财务风险等 |
| description | string | ✅ | 风险描述 | 50-100字 |
| impact | string | ✅ | 影响程度 | "高"、"中"、"低" |
| likelihood | string | ✅ | 发生概率 | "高"、"中"、"低" |
| mitigation | string | ✅ | 应对措施 | 50-100字 |

### investor_qa[] 字段

| 字段名 | 类型 | 必需 | 说明 |
|--------|------|------|------|
| question | string | ✅ | 投资者问题 |
| answer | string | ✅ | 管理层回答 |

---

## 常见错误清单

### ❌ 错误的字段名（严禁使用）

| 错误字段名 | 正确字段名 | 错误原因 |
|-----------|-----------|---------|
| financial_metrics | financial_data | 字段名不匹配 |
| business_breakdown | segment_data | 字段名不匹配 |
| shareholder_info | shareholder_data | 字段名不匹配 |
| shareholder_name | name | 股东字段名不匹配 |
| shareholding_number | shares | 股东字段名不匹配 |
| shareholding_ratio | ratio | 股东字段名不匹配 |
| top_10_shareholders | 直接使用 shareholder_data | 多余的嵌套层级 |

### ❌ 错误的数据结构

**错误示例1**：
```json
{
  "shareholder_info": {
    "top_10_shareholders": [...]
  }
}
```
**正确**：
```json
{
  "shareholder_data": [...]
}
```

**错误示例2**：
```json
{
  "financial_metrics": {
    "revenue": {...}
  }
}
```
**正确**：
```json
{
  "financial_data": {
    "revenue": {...}
  }
}
```

**错误示例3**：
```json
{
  "business_breakdown": {
    "segments": [...]
  }
}
```
**正确**：
```json
{
  "segment_data": {
    "segments": [...]
  }
}
```

---

## 验证清单

在生成 financial_data.json 后，请检查：

- [ ] 所有顶级字段名是否正确（basic_info, financial_data, segment_data, shareholder_data）
- [ ] 是否使用了错误的字段名（financial_metrics, business_breakdown, shareholder_info）
- [ ] shareholder_data 是否是数组，不是对象
- [ ] 股东字段是否使用正确的名称（name, shares, ratio）
- [ ] financial_data 是否包含至少6年的数据
- [ ] segment_data.segments 是否存在
- [ ] 所有年份格式是否正确（历史年份用数字，预测年份加E）

---

## 快速参考

### 必需字段速查表

**financial_data.json**：
```
✓ basic_info
✓ financial_data
  ✓ revenue
  ✓ revenue_growth
  ✓ cost
  ✓ gross_margin
  ✓ gross_margin_growth
  ✓ net_profit
  ✓ net_profit_growth
✓ segment_data
  ✓ segments
✓ shareholder_data
  ✓ name
  ✓ shares
  ✓ ratio
```

**analysis_content.json**：
```
✓ basic_info_text
✓ origin_story_text
✓ main_business_text
✓ company_points
✓ customers_text
✓ competition_analysis
✓ investor_qa
✓ risk_analysis
✓ ai_investment_advice
```

---

## 联系与支持

如果发现字段名不一致或有疑问，请参考：
- `references/data-format-spec.md` - 详细的数据格式规范
- `references/financial_data_template.json` - 完整的JSON示例模板
- `scripts/generate_word_report.py` - 脚本中定义的验证函数
