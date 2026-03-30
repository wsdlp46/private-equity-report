---
name: private-equity-report-generator
description: 根据上市公司财报生成专业私募投资报告；当用户需要基于财报生成投资分析报告、批量制作私募投资材料或自动化生成投资报告时使用
dependency:
  python:
    - python-docx>=1.2.0
    - pdfplumber>=0.11.0
    - openpyxl>=3.1.2
    - beautifulsoup4>=4.12.0
    - requests>=2.31.0
    - pandas>=2.0.0
    - lxml>=4.9.0
openclaw_adapted: true
version: "2.6"
---

# 私募投资报告生成器（OpenClaw 适配版 v2.6）

## OpenClaw 适配说明

本 Skill 原为扣子空间（Coze）开发，已适配 OpenClaw 环境。v2.5 版本改用东方财富 DataCenter API（妙想 API 已停用），支持 A 股 + 港股。

### 环境变量

| 变量 | 说明 | 必需 |
|------|------|------|
| `MX_APIKEY` | 东方财富 DataCenter API Key（与妙想同 Key） | 是 |

### 支持市场

| 市场 | 代码格式 | 示例 | 数据源 |
|------|---------|------|--------|
| A 股（沪） | 6位数字，6开头 | 600519 | DataCenter API + AKShare + Jina |
| A 股（深） | 6位数字，0/3开头 | 002851 | DataCenter API + AKShare + Jina |
| 港股 | 数字.HK | 01810.HK 或 1810 | 雪球 + Jina |

### 数据采集方案

v2.5 重大更新：妙想 API（`mkapi2.dfcfs.com`）已停用，改用东方财富 DataCenter API（`datacenter.eastmoney.com`）。

### 数据源优先级

| 数据类型 | 第一优先 | 第二优先 | 第三优先 |
|---------|---------|---------|---------|
| **财务指标** | DataCenter API（RPT_LICO_FN_CPD） | AKShare | 东方财富网页（Jina） |
| **估值数据** | 东方财富API（直接） | AKShare | 雪球（Jina） |
| **研报/评级** | Jina 抓取东方财富研报 | — | — |
| **竞争分析** | Jina 搜索 | — | — |
| **股东信息** | AKShare（A股流通股东） | 同花顺（Jina） | 港股暂不支持 |
| **公司概况** | 东方财富API（直接） | 雪球（Jina） | — |
| **实时行情** | AKShare（日线数据） | 雪球（Jina） | — |

### 数据源说明

| 数据源 | 说明 | 需要Key |
|--------|------|---------|
| **妙想** | 东方财富官方金融大模型API，数据最权威 | `MX_APIKEY` |
| **AKShare** | 开源Python金融数据库，覆盖股东等独家数据 | 无需 |
| **东方财富API** | 直接调用东方财富公开接口 | 无需 |
| **Jina** | 网页抓取代理，免费且境内可用 | 无需 |
| **雪球** | 港股估值数据，通过Jina抓取 | 无需 |

### 自动数据爬取脚本

使用适配版脚本自动获取公司数据（支持 A 股 + 港股）：

```bash
# A 股示例
python3 scripts/fetch_company_data_jina.py \
  --stock_code 002851 \
  --output company_data.json

# 港股示例
python3 scripts/fetch_company_data_jina.py \
  --stock_code 01810.HK \
  --output company_data.json
```

### 工作流程（OpenClaw 版）

```
步骤1: 运行 fetch_company_data_jina.py 获取公司基础数据（财务/估值/股东/业务板块）
步骤2: 用 OpenClaw sessions_spawn 调用 LLM 生成专业投资分析内容
步骤3: 运行 generate_word_report.py 将数据和分析内容合并生成 Word 报告
```

#### 步骤详解

| 步骤 | 方式 | 输入 | 输出 | 说明 |
|------|------|------|------|------|
| 1 | `fetch_company_data_jina.py` | 股票代码 | `financial_data.json` | 妙想+AKShare+Jina 获取数据 |
| 2 | `sessions_spawn`（子代理） | 财务数据摘要 | `analysis_content.json` | LLM 生成专业分析 |
| 3 | `generate_word_report.py` | `financial_data.json` + `analysis_content.json` | `.docx` | 生成 Word 报告 |

#### Step 2: 用 sessions_spawn 生成分析内容

通过 OpenClaw 的 sessions_spawn 启动子代理，使用当前会话已配置的模型生成分析内容。子代理自动使用已有的 API 密钥，无需额外配置。

**子代理任务模板**：

1. **数据搜索**：使用 `web_search` 搜索以下信息（A股和港股均适用）：
   - `{公司名称}+最新研报+目标价+评级` — 获取券商目标价和评级
   - `{公司名称}+股东+持股比例` — 补充股东信息（港股特别需要）
   - `{公司名称}+竞争格局+行业地位` — 获取竞争分析数据
   - `{公司名称}+风险+不确定性` — 获取风险因素
   - `{公司名称}+投资者问答+业绩会` — 获取管理层观点

2. **生成分析**：读取 `financial_data.json` 中的公司信息、财务数据、分业务、股东、估值数据，结合搜索到的研报/股东/竞争数据，生成完整的 `analysis_content.json`（包含 basic_info_text、financial_note、financial_summary、origin_story_text、main_business_text、company_points、customers_text、competition_analysis、investor_qa、ai_investment_advice、risk_analysis 字段）。

3. **保存**：将完整的 JSON 保存到 `analysis_content.json`（与 `financial_data.json` 同目录）。

### analysis_content.json 字段格式规范

**⚠️ 必须严格遵守格式，否则报告生成异常**

#### competition_analysis 格式
```json
{
  "competition_analysis": {
    "dimensions": ["维度1", "维度2"],
    "competitors": [
      {
        "name": "公司名",
        "metrics": {
          "维度1": "该维度的描述",
          "维度2": "该维度的描述"
        }
      }
    ],
    "analysis_text": "综合分析文字"
  }
}
```

#### valuation_analysis 格式（新增，必须包含）
```json
{
  "valuation_analysis": {
    "current_pe": "当前PE值",
    "current_pb": "当前PB值",
    "current_price": "当前股价",
    "market_cap": "总市值（亿）",
    "pe_history": "PE历史水平分析（100字）",
    "pb_history": "PB历史水平分析（100字）",
    "industry_comparison": "行业对比分析（100字）",
    "assessment": "估值水平评估（100字）"
  }
}
```

#### segment_data 格式（分业务）
每个业务板块必须包含 `cost` 和 `gross_margin_growth` 字段：
```json
{
  "segment_data": {
    "segments": [
      {
        "segment_name": "业务名",
        "revenue": {"2022": "100", "2023": "120"},
        "ratio": {"2022": "50%", "2023": "55%"},
        "cost": {"2022": "80", "2023": "90"},
        "gross_margin": {"2022": "20%", "2023": "25%"},
        "gross_margin_growth": {"2022": "-", "2023": "5%"}
      }
    ]
  }
}
```

#### company_points 格式（公司要点）
必须包含至少5个要点，每个要点50字以上：
```json
{
  "company_points": [
    "要点1：详细描述公司核心竞争力和投资逻辑（50字以上）",
    "要点2：详细描述公司业务优势和市场地位（50字以上）",
    "要点3：详细描述公司增长动力和未来前景（50字以上）",
    "要点4：详细描述公司风险因素和应对措施（50字以上）",
    "要点5：详细描述公司估值水平和投资建议（50字以上）"
  ]
}
```

#### 报告期格式规范（重要）
**报告期必须按以下格式排列：**
1. 历年年报数据：2019年报、2020年报、2021年报、2022年报、2023年报、2024年报
2. 最新一期季报/快报：2025三季报（或最新可获取的数据）

**示例：**
```json
{
  "financial_data": {
    "revenue": {
      "2019年报": "21.50",
      "2020年报": "20.88",
      "2021年报": "24.70",
      "2022年报": "22.89",
      "2023年报": "23.83",
      "2024年报": "27.93",
      "2025三季报": "14.31"
    }
  }
}
```

#### 分业务数据规范（重要）
1. **只取一种分类方式**：优先按业务类型，如果没有则按产品分类，不要同时取两种
2. **过滤不连续年份**：只保留至少有2年数据的业务板块，过滤掉只有1年数据的板块
3. **年份一致性**：所有业务板块的年份数据应该与主财务表格一致

#### 报告质量检查清单（必须执行）
在发送报告给用户之前，必须执行以下检查：

1. **数据完整性检查**：
   - [ ] 主财务表格：所有百分比字段（增长率、毛利率、净利率）都有数据
   - [ ] 分业务表格：毛利率增长率有数据（第一年显示"-"是正常的）
   - [ ] 股东表格：合计行存在，持股数量和比例正确
   - [ ] 估值分析：有估值数据表格（PE、PB、市值等）

2. **内容质量检查**：
   - [ ] 公司要点：至少5个，每个50字以上
   - [ ] 估值分析：有估值数据表格 + 详细分析内容（PE历史、PB历史、行业对比、评估）
   - [ ] 免责声明：只有1段，不重复
   - [ ] 投资建议：有详细投资建议，包含估值分析

3. **格式检查**：
   - [ ] 报告期顺序：2019年报 → 2024年报 → 2025三季报
   - [ ] 分业务年份：与主财务表格年份一致
   - [ ] 股东持股数量：显示"万股"格式
   - [ ] 所有表格：无空单元格（除了设计为"-"的单元格）

4. **逻辑检查**：
   - [ ] 增长率：净利润从正转负时，增长率应该显示负值（如-568%）
   - [ ] 毛利率：应在0-100%之间
   - [ ] 净利率：可以为负值（亏损公司）

**重要：必须在发送报告前完成上述检查，否则不能发送！**

### 与扣子空间版本的差异

| 功能 | 扣子空间 | OpenClaw v2.2 |
|------|---------|---------------|
| 支持市场 | A 股 | A 股 + 港股 |
| 数据搜索 | 内置搜索 | 妙想搜索 + Jina |
| PDF解析 | 内置 | pdfplumber（已安装） |
| 网页爬取 | 内置爬虫 | Jina 抓取 |
| 公司概况 | 内置 | 东方财富API / 雪球 |
| 财务数据 | 内置 | 妙想API（优先）+ AKShare + Jina |
| 估值数据 | 内置 | 妙想API（优先）+ 东方财富 + 雪球 |
| 研报/评级 | 内置 | 妙想搜索（券商研报+目标价） |
| 竞争分析 | 内置 | 妙想搜索（券商深度报告） |
| 股东信息 | 内置 | AKShare（A股） |
| 报告生成 | python-docx | python-docx（相同） |
| AI分析 | 原生模型 | 当前模型 |

### 已知限制

| 问题 | 状态 | 说明 |
|------|------|------|
| 港股股东信息 | ⚠ 暂不支持 | 雪球港股页面不展示股东数据 |
| 验证脚本误报 | ⚠ 已知bug | 忽略表格，误报"空章节" |
| 营收数据阈值 | ⚠ 警告 | 大市值公司营收会触发"数值过大"警告（正常） |

---

## 任务目标

- 本 Skill 用于：根据上市公司财报数据自动生成符合私募投资机构标准的专业投资报告
- 能力包含：解析多格式财报、提取关键财务指标、生成结构化Word报告、智能投资分析
- 触发条件：用户提供财报文件并要求生成投资报告，或需要批量生成投资分析材料

## 前置准备

### 依赖安装
脚本运行需要以下Python依赖包，已在dependency字段中声明：
```
python-docx==1.2.0      # Word文档生成
pdfplumber>=0.11.0     # PDF解析
openpyxl>=3.1.2        # Excel解析
beautifulsoup4>=4.12.0  # HTML解析
requests>=2.31.0       # HTTP请求
pandas>=2.0.0          # 数据处理
lxml>=4.9.0            # XML/HTML解析
```

### 重要：字段名规范

**⚠️ 必须严格遵守字段名规范**：在生成数据时，必须使用正确的字段名，否则会导致报告生成失败。

**必需字段名**（financial_data.json）：
- `basic_info` - 公司基本信息
- `financial_data` - 财务指标数据（❌ 不要使用 financial_metrics）
- `segment_data` - 分业务数据（❌ 不要使用 business_breakdown）
- `shareholder_data` - 股东信息（❌ 不要使用 shareholder_info）

**股东字段名**：
- `name` - 股东名称（❌ 不要使用 shareholder_name）
- `shares` - 持股数量（❌ 不要使用 shareholding_number）
- `ratio` - 持股比例（❌ 不要使用 shareholding_ratio）

**快速参考**：
- 完整字段名清单：见 [references/field-name-checklist.md](references/field-name-checklist.md)
- JSON示例模板：见 [references/financial_data_template.json](references/financial_data_template.json)
- 详细格式规范：见 [references/data-format-spec.md](references/data-format-spec.md)

### 输入数据准备
用户需提供以下数据之一：

1. **财报文件**（推荐）：
   - PDF格式：上市公司年报、季报
   - Excel格式：财务数据表格
   - HTML格式：财报网页
   - CSV格式：结构化财务数据

2. **关键信息补充**（可选）：
   - 股票代码：如 002851
   - 公司名称：如 麦格米特
   - 报告期数：如近5年数据
   - 客户故事、重要事件等

### 数据格式要求
财报文件需包含以下关键信息：
- 基本财务指标：营业收入、营业成本、净利润、毛利率、净利率
- 分业务收入：各产品线/业务板块收入和占比
- 股东信息：十大股东持股情况
- 研发投入：研发费用、研发费用率
- 客户和供应商：前五大客户/供应商

详细格式规范见 [references/data-format-spec.md](references/data-format-spec.md)

**重要：数据单位标准化**
- 所有财务数据必须统一为"亿元"单位
- 解析脚本会自动检测并转换单位（万元→亿元）
- 报告生成时会自动验证数据单位的一致性
- 如果发现单位异常，会显示警告信息

## 操作步骤

### 阶段0：文件预检（可选但建议）
- **验证文件格式**：确认上传的财报文件格式正确（PDF/Excel/HTML/CSV）
- **检查文件可读性**：验证文件是否损坏或加密
- **记录数据来源**：标注数据的主要来源（公司年报、东方财富、同花顺等）
- **如果文件损坏**：提示用户提供替代文件或建议使用其他数据源

### 标准流程

#### 1. 数据准备与解析（关键步骤）

- **用户提供财报文件**：接收用户上传的财报文件（PDF/Excel/HTML/CSV）
- **智能体解析财报**：智能体必须仔细阅读财报文件，提取**所有可用的财务数据**

**重要：财务数据提取规则**
智能体在解析财报时，必须遵循以下原则：

1. **优先按业务板块组织数据**：
   - **优先级1**：按产品/业务板块划分（如：智能家电电控、工业电源、新能源汽车部件等）
   - **优先级2**：按业务类型划分（如：主营业务、其他业务等）
   - **优先级3**：按地区划分（仅当财报中没有按业务板块的数据时）
   - **示例**：如果财报中既有按业务划分的数据，也有按地区划分的数据，**只提取按业务划分的数据**

2. **完整性原则**：必须提取财报中**所有业务板块**的财务数据
   - 检查财报中是否有按产品/业务划分的数据
   - 检查业务板块的划分方式（产品线、事业部、业务单元等）
   - **禁止遗漏任何业务板块的数据**

3. **数据字段完整性**：每个业务板块的数据必须包含以下所有字段：
   - **必需字段**：
     - `revenue`：营业收入（按年份）
     - `ratio`：收入比例（按年份）
   - **推荐字段**：
     - `cost`：营业成本（按年份）
     - `gross_margin`：毛利率（按年份）
     - `gross_margin_growth`：毛利率增长率（按年份）

4. **数据提取示例**（按业务板块）：
   ```json
   {
     "segment_data": {
       "segments": [
         {
           "segment_name": "智能家电电控",
           "revenue": {"2021": "21.71", "2022": "20.91", "2023": "26.19"},
           "ratio": {"2021": "52.24%", "2022": "38.17%", "2023": "38.78%"},
           "cost": {"2021": "16.67", "2022": "15.84", "2023": "19.52"},
           "gross_margin": {"2021": "23.20%", "2022": "24.25%", "2023": "25.48%"}
         },
         {
           "segment_name": "工业电源",
           "revenue": {"2021": "12.50", "2022": "14.20", "2023": "17.50"},
           "ratio": {"2021": "30.07%", "2022": "25.93%", "2023": "25.91%"},
           "cost": {"2021": "9.00", "2022": "10.30", "2023": "12.70"},
           "gross_margin": {"2021": "28.00%", "2022": "27.46%", "2023": "27.43%"}
         },
         {
           "segment_name": "新能源汽车部件",
           "revenue": {"2021": "7.35", "2022": "19.67", "2023": "23.85"},
           "ratio": {"2021": "17.69%", "2022": "35.90%", "2023": "35.31%"},
           "cost": {"2021": "5.88", "2022": "15.74", "2023": "19.08"},
           "gross_margin": {"2021": "20.00%", "2022": "20.00%", "2023": "20.00%"}
         }
       ]
     }
   }
   ```
           "cost": {"2021": "21.4", "2022": "25.6", "2023": "32"},
           "gross_margin": {"2021": "20%", "2022": "20%", "2023": "20%"}
         }
       ]
     }
   }
   ```

4. **数据缺失处理**：
   - 如果财报中某个业务板块的某些字段缺失，标注为空字符串`""`
   - **禁止直接跳过整个业务板块**
   - 示例：
     ```json
     {
       "segment_name": "新兴业务",
       "revenue": {"2021": "10", "2022": "12"},
       "ratio": {"2021": "6%", "2022": "6%"},
       "cost": {},  // 成本数据缺失，但必须保留空字典
       "gross_margin": {}  // 毛利率数据缺失，但必须保留空字典
     }
     ```

5. **年份数据完整性**：
   - 每个业务板块的数据必须包含财报中所有可用的年份
   - 至少包含最近6年的数据（3-4年历史 + 2-3年预测）
   - **禁止只提取最近1-2年的数据**

**财务数据完整性检查清单**：
- [ ] 是否提取了财报中所有业务板块的数据？（如：智能家电电控、工业电源、新能源汽车部件等）
- [ ] 每个业务板块的数据是否包含所有年份？（至少6年）
- [ ] 每个业务板块的数据是否包含必需字段（revenue、ratio）？
- [ ] 公司整体财务数据是否完整？（至少9个指标：revenue、revenue_growth、cost、gross_margin、gross_margin_growth、net_profit、net_profit_growth、net_margin、net_margin_growth）
- [ ] 股东信息是否完整？（前十大股东）
- [ ] **估值数据是否完整？**（market_cap、pe、pb或ps、pcf）
- [ ] 是否有任何业务板块的数据被遗漏？

**重要：估值数据采集（必需）**
在解析财报的同时，**必须同步采集最新的估值数据**，用于估值分析章节：

1. **必需采集的估值数据**：
   - `market_cap`：当前市值（亿元）
   - `pe`：市盈率（倍）- 盈利公司必需
   - `pb`：市净率（倍）- 盈利公司必需
   - `ps`：市销率（倍）- 亏损公司必需
   - `pcf`：市现率（倍）- 亏损公司必需

2. **数据来源建议**：
   - **东方财富网**：查看个股页面，在"财务分析"或"估值分析"标签页获取
   - **同花顺**：个股F10中的估值指标
   - **雪球**：个股页面的估值数据
   - **新浪财经**：个股行情页面的估值指标

3. **采集时机**：
   - 在解析财报的同时，立即访问财经网站采集估值数据
   - 估值数据应使用**最新交易日**的数据
   - **禁止在生成报告时才采集估值数据**

4. **数据格式**：
   ```json
   {
     "valuation_data": {
       "market_cap": "120.5",
       "pe": "19.23",
       "pb": "2.56",
       "ps": "1.78",
       "pcf": "15.34"
     }
   }
   ```

5. **盈利判断规则**：
   - 如果公司最近年度净利润 > 0：采集 `market_cap`、`pe`、`pb`
   - 如果公司最近年度净利润 < 0：采集 `market_cap`、`ps`、`pcf`
   - 建议同时采集所有指标，系统会自动选择合适的指标

5. **多源数据验证**（强烈建议）：
   - **数据来源标注**：在JSON中记录数据的主要来源和次要来源
   - **交叉验证规则**：
     - 优先级1：官方来源（公司年报、交易所公告）
     - 优先级2：知名财经平台（东方财富、同花顺、巨潮资讯）
     - 优先级3：其他可靠来源
   - **数据冲突处理**：
     - 当不同来源数据不一致时，以官方来源为准
     - 在备注中标注数据来源和可能的差异
     - 对于重要数据（如营业收入），建议从至少2个来源验证
   - **示例**：
     ```json
     {
       "basic_info": {
         "stock_code": "002851",
         "data_sources": ["公司年报", "东方财富"]
       },
       "data_metadata": {
         "fetch_time": "2025-03-18T10:30:00Z",
         "primary_source": "公司年报",
         "secondary_sources": ["东方财富", "同花顺"],
         "data_quality": "高",
         "notes": "部分分业务数据根据年报附注推算"
       }
     }
     ```

#### 2. 智能体分析内容生成（核心步骤）

智能体需要**主动爬取和补充**所需数据，生成以下章节的完整内容：

**重要：智能体必须确保数据完整性，避免在最终报告中出现占位符**

**必须爬取的数据**：
1. **股东信息**：通过搜索"公司名称 十大股东"或访问公司官网获取最新的十大股东信息
2. **竞争对手信息**：搜索行业报告、公司对比分析，获取主要竞争对手的详细数据
3. **客户信息**：搜索"公司名称 客户"、"公司名称 合作伙伴"等获取重要客户信息
4. **历史渊源**：搜索公司历史、创始人故事、重要合作等
5. **财务数据补充**：**重要！** 确保所有业务板块的数据都已获取
   - 检查财报中是否有按地区划分的数据（如中国、德国de、美国等）
   - 检查是否有按产品/业务划分的数据（如产品A、产品B、产品C等）
   - 检查是否有按子公司划分的数据
   - 如果财报中有多维度数据，必须全部提取并记录到JSON中
   - 示例：财报中如果有"德国子公司"、"中国子公司"、"美国子公司"的数据，都必须记录

**数据完整性检查清单**：
- [ ] 财务数据是否包含所有年份（至少6年）？
- [ ] 财务数据是否包含所有业务板块（如产品A、产品B等）？
- [ ] 股东信息是否完整（前十大股东）？
- [ ] 分业务数据是否完整（各业务板块的收入、成本、毛利率）？
- [ ] 是否有任何业务板块的数据缺失？

**生成文件检查清单**：
- [ ] financial_data.json 是否已生成？（由脚本 parse_financial_report.py 生成）
- [ ] analysis_content.json 是否已生成？（由智能体生成，包含9个章节的文字内容）
- [ ] company_info.json 是否已生成？（可选，包含客户信息）
- [ ] analysis_content.json 中的字段名是否正确？（ai_investment_advice 不是 shareholder_note）

**必须生成的章节**：

**字段说明**：analysis_content.json 中各字段的含义和显示位置

| 字段名 | 字数要求 | 显示位置 | 说明 |
|--------|---------|---------|------|
| basic_info_text | 200-300字 | 一、公司基本情况 | 公司简介、财务概况 |
| financial_note | 50-100字 | 一、公司基本情况（表格下方） | 财务数据简要说明 |
| financial_summary | 200字以内 | 一、公司基本情况（财务点评） | 对当前表格财务数据的点评分析 |
| origin_story_text | 200-300字以内 | 二、公司股东情况（股东表格后） | 股东变化的关键事件 |
| main_business_text | 300-500字 | 三、主营业务 | 各业务板块的产品、技术、市场定位 |
| company_points | 3-5个，每个100-150字 | 四、公司要点 | 核心投资逻辑 |
| customers_text | 200-400字 | 五、公司客户 | 重要客户列表和合作情况 |
| competition_analysis | - | 六、竞争对比分析 | 与竞争对手的多维度对比 |
| risk_analysis | 5-7个风险项 | 七、风险分析 | 识别并评估主要风险 |
| investor_qa | 3-5个问答 | 八、投资者关系问答 | 典型投资者问答 |
| ai_investment_advice | 500字以内 | 十、估值分析 | 综合投资建议（含估值分析） |

**详细要求**：
1. **公司基本情况**（basic_info_text）：公司简介、财务报表（add_multi_year_financial_table）和财务点评（financial_summary）
2. **公司股东情况**（origin_story_text）：**必须包含前十大股东数据**以及股东变化关键事件（200-300字以内）
3. **主营业务**（main_business_text）：各业务板块的产品、技术、市场定位
4. **公司要点**（company_points）：3-5个核心投资逻辑，每个100-150字
5. **公司客户**（customers_text）：**必须包含重要客户列表**和合作情况
6. **竞争对比分析**（competition_analysis）：与主要竞争对手的多维度对比（结构化数据）
7. **投资者关系问答**（investor_qa）：3-5个典型问答（问题+回答）
8. **估值分析**（ai_investment_advice）：提供简要的投资建议，包含估值指标分析
9. **风险分析**（risk_analysis）：识别并评估主要风险
   - 至少5-7个主要风险类别
   - 每个风险项包含：风险类别、描述、影响程度、发生概率、应对措施
   - 综合评估总结（100-150字）

**智能体工作流程**：
```
1. 读取财务数据JSON（financial_data.json）
2. **数据完整性检查（重要！）**：
   - 检查financial_data.json中是否包含所有业务板块的数据？
   - 检查每个业务板块的数据是否包含所有年份（至少6年）？
   - 检查每个业务板块的数据是否包含必需字段（revenue、ratio）？
   - **检查估值数据是否完整？**（market_cap、pe、pb或ps、pcf）
   - 如果发现数据缺失，必须重新解析财报或搜索补充数据
   - **禁止在数据不完整的情况下继续生成报告**
3. 检查其他数据完整性：
   - 股东信息是否完整？如否，主动搜索补充
   - 竞争对手信息是否齐全？如否，主动搜索补充
   - 客户信息是否齐全？如否，主动搜索补充
   - **客户信息建议单独保存到 company_info.json**（包含 customers 字段）
4. 分析财务指标：盈利能力、成长性、业务结构
5. 搜索补充信息：竞争对手、客户故事、行业新闻、股东信息
6. 生成完整内容：按照格式规范生成analysis_content.json
7. （可选）生成 company_info.json，包含客户信息

---

### ⚠️ 核心任务：必须创建 analysis_content.json 文件

**重要性**：此文件是生成Word报告的必要输入，**没有此文件将无法生成报告**

**操作步骤**：
1. 完成上述6个步骤的内容生成
2. 将生成的所有内容按照 [references/agent-content-format.md](references/agent-content-format.md) 中的JSON格式组织
3. 使用 `write_file` 工具将内容保存为 `./analysis_content.json` 文件

**示例代码**（智能体执行）：
```python
# 1. 生成各章节内容
basic_info_text = "麦格米特是一家专注于电气控制与节能领域的国家高新技术企业..."
# (其他章节内容...)

# 2. 组织为JSON格式
content = {
  "basic_info_text": basic_info_text,
  "financial_note": "注：公司精密连接业务当前毛利率较低...",
  "origin_story_text": origin_story_text,
  "main_business_text": main_business_text,
  "company_points": [point1, point2, point3],
  "customers_text": customers_text,
  "competition_analysis": {
    "dimensions": ["市场份额", "技术能力", "客户结构", "成本控制", "增长潜力", "风险点"],
    "competitors": [...],
    "analysis_text": "与汇川技术相比..."
  },
  "investor_qa": [...],
  "ai_investment_advice": "综合分析麦格米特的财务状况和业务前景，建议积极关注...",
  "risk_analysis": {
    "risk_items": [
      {
        "category": "市场风险",
        "description": "智能家电市场竞争加剧，可能导致产品价格下降...",
        "impact": "中",
        "likelihood": "高",
        "mitigation": "持续加大研发投入，提升产品竞争力..."
      },
      {
        "category": "技术风险",
        "description": "电力电子技术迭代快速，可能出现技术路线替代风险...",
        "impact": "高",
        "likelihood": "中",
        "mitigation": "关注行业技术趋势，及时调整研发方向..."
      }
    ],
    "summary": "公司面临的主要风险包括市场风险、技术风险和客户集中度风险..."
  }
}

# 3. 保存为JSON文件（使用 write_file 工具）
import json
write_file(
  file_path="./analysis_content.json",
  content=json.dumps(content, ensure_ascii=False, indent=2),
  append=False
)
```

**验证方法**：
- 检查当前目录下是否存在 `analysis_content.json` 文件
- 使用 `read_file` 工具读取文件，确认JSON格式正确
- 确认文件包含所有必需字段：basic_info_text, origin_story_text, main_business_text, company_points, customers_text, competition_analysis, investor_qa, ai_investment_advice, risk_analysis

---

### 阶段2：数据质量检查（新增）

在调用脚本生成报告之前，必须执行数据质量检查：

1. **数据单位标准化检查**：
   - 确认所有财务数据的单位一致（亿元）
   - 检查是否有混淆万元和亿元的情况
   - 验证数据量级是否合理（如：上市公司收入通常在亿元级别）

2. **数据合理性校验**：
   - 检查营业收入是否为负值（异常）
   - 检查毛利率是否在0-100%之间
   - 检查ROE是否在合理范围（-50%至50%）
   - 检查增长率是否异常（如>500%）

3. **字段完整性验证**：
   - 确认 `financial_data` 包含所有9个必需字段
   - 确认 `segment_data.segments` 包含财报中所有业务板块
   - 确认 `shareholder_data` 包含股东信息
   - 确认 `basic_info_text` 包含所有基本信息
   - 确认 `main_business_text` 包含业务概述
   - 确认 `risk_analysis` 包含风险项目列表

4. **占位符清理检查**：
   - 检查所有文本字段是否包含占位符（如 "..."、"待补充"、"N/A"）
   - 检查是否有空数组或空对象
   - 如发现占位符，必须补充实际内容或标注为"数据不可用"

**数据质量检查操作**：
- 使用 `read_file` 工具读取 `analysis_content.json`
- 逐项检查上述质量标准
- 如发现问题，通过 `write_file` 工具修正数据后重新检查
- **仅当所有检查通过后，才进入下一步调用脚本**

---

### 阶段3：调用脚本生成报告

**执行步骤**：
1. **调用报告生成脚本**：
   ```bash
   python /workspace/projects/private-equity-report-generator/scripts/generate_word_report.py \
     --json_path=./analysis_content.json \
     --output_path=./investment_report.docx
   ```

2. **验证输出文件**：
   - 检查当前目录下是否生成了 `investment_report.docx`
   - 文件大小应 > 500KB（说明内容完整）
   - 使用 `read_file` 工具读取文件的前200行，确认Word文件结构正确

---

### 阶段4：报告后验证

7. **最终数据完整性验证**：
   - 确认所有必需字段都有数据
   - 确认所有业务板块的数据都已包含
   - 确认没有占位符或空数据
   - 如有任何数据缺失，必须补充后再生成报告
```

**数据完整性验证标准**：
- ✅ 公司整体财务数据：9个指标齐全，至少6年数据
- ✅ 分业务数据：财报中所有业务板块都已提取，每个包含至少6年数据
- ✅ 股东信息：前十大股东完整
- ✅ 客户信息：至少3-5个重要客户
- ✅ 竞争对手信息：至少2-3个主要竞争对手的详细数据
- ❌ 禁止：只提取部分业务板块的数据
- ❌ 禁止：只提取最近1-2年的数据
- ❌ 禁止：跳过财报中已存在的数据

**内容格式规范**：
详见 [references/agent-content-format.md](references/agent-content-format.md)

**生成示例**：
智能体分析后生成完整的 `analysis_content.json` 文件：
```json
{
  "basic_info_text": "麦格米特是一家专注于电气控制与节能领域的国家高新技术企业...",
  "origin_story_text": "麦格米特与华为的渊源...",
  "main_business_text": "公司业务主要分类为智能家电电控产品...",
  "company_points": [
    "智能家电市场规模庞大，变频空调与智能卫浴成为公司营收主力...",
    "英伟达服务器电源供应商，麦格米特在2024年10月公告中确认..."
  ],
  "customers_text": "在智能家电电控产品领域，麦格米特与博世西门子...",
  "competition_analysis": {
    "dimensions": ["市场份额", "技术能力", "客户结构"],
    "competitors": [...]
  },
  "investor_qa": [
    {
      "question": "基于公司海外收入占比接近50%...",
      "answer": "公司早在十数年前已经前瞻布局海外市场..."
    }
  ],
  "ai_investment_advice": "综合分析麦格米特的财务状况和业务前景，建议积极关注..."
}
```

#### 3. 报告生成
- **前置条件检查**：
  - ⚠️ **必须**：确保 `./analysis_content.json` 文件已存在且格式正确
  - ⚠️ **必须**：确保 JSON 包含所有必需字段
  - ⚠️ **必须**：已通过阶段2的数据质量检查
  - 如果缺少文件或检查未通过，请返回前序步骤，先完成数据准备
- **调用生成脚本**：执行 `scripts/generate_word_report.py` 生成Word报告
  ```bash
  python3 scripts/generate_word_report.py \
    --financial_data financial_data.json \
    --analysis_content analysis_content.json \
    --output 投资报告.docx
  ```
- **报告校验**：检查生成的报告中是否还有占位符（如"[财务数据格式错误]"、"[股东信息待补充]"等），如有则重新补充数据

#### 4. 输出与交付
- **Word文档输出**：生成符合私募投资机构标准的Word格式报告
- **结构说明**：报告包含10个章节（含风险分析章节），严格遵循模板结构
- **质量检查**：确保数据准确、分析专业、格式规范

### 可选分支

- **当用户提供多种数据源**：优先使用结构化数据（Excel/CSV），PDF作为补充
- **当数据不完整**：提示用户提供缺失的关键指标，或智能体基于已有数据推算
- **当需要特定定制**：根据用户需求调整报告结构或增加特定模块

## 资源索引

### 必要脚本
- [scripts/generate_word_report.py](scripts/generate_word_report.py)
  用途：生成Word格式投资报告（接收财务数据和智能体生成的分析内容）
  参数：--financial_data 财务数据JSON文件路径，--analysis_content 智能体生成内容JSON文件路径，--output 输出Word文件路径，--debug 启用调试模式
  说明：该脚本会自动进行数据单位标准化、财务合理性校验和报告内容验证

### 领域参考
- [references/agent-content-format.md](references/agent-content-format.md)
  何时读取：智能体生成内容前，了解需要生成的章节和格式要求
  内容：智能体生成内容的格式规范、各章节要求和示例

- [references/data-format-spec.md](references/data-format-spec.md)
  何时读取：准备输入数据前，了解财报文件的格式要求
  内容：详细的财务数据格式定义和示例

- [references/financial_data_template.json](references/financial_data_template.json)
  何时读取：生成 financial_data.json 时，参考完整的JSON结构示例
  内容：标准的 financial_data.json 文件模板，包含所有必需字段

- [references/field-name-checklist.md](references/field-name-checklist.md)
  何时读取：生成数据前，验证字段名是否正确
  内容：所有必需字段的清单和常见错误对照

- [references/report-template-guide.md](references/report-template-guide.md)
  何时读取：生成报告前，了解报告的标准结构
  内容：报告章节结构、格式要求和示例

- [references/financial-metrics-guide.md](references/financial-metrics-guide.md)
  何时读取：分析财务数据时，参考各财务指标的含义和分析方法
  内容：关键财务指标定义、计算方法和分析要点

### 输出资产
- 生成的Word报告文件，可直接交付给私募投资机构使用

## 注意事项

- **智能体数据获取职责**：
  - 智能体必须主动爬取和补充数据，不能依赖占位符
  - 股东信息：必须通过搜索或访问公司官网获取最新的十大股东完整数据
  - 财务数据：如果财报数据不完整，必须通过公开渠道补充
  - 竞争对手信息：必须搜索行业报告，获取至少2-3个主要竞争对手的详细数据
  - 客户信息：必须搜索公司客户、合作伙伴等信息
  - **禁止在最终报告中出现任何占位符**（如"[财务数据格式错误]"、"[股东信息待补充]"等）

- 数据准确性：确保从财报中提取的财务指标准确无误，必要时人工核对
- 格式一致性：严格遵循模板结构，保持报告格式统一
- 内容专业性：投资分析部分需体现专业性，避免主观臆断
- 敏感信息处理：注意保护未公开的内幕信息，仅使用公开数据
- 异常处理：财报解析失败时，提供清晰的错误提示和解决方案
- 智能体角色：充分利用智能体的分析能力，生成高质量的投资观点和分析内容

## 使用示例

### 示例1：完整工作流（推荐）
```bash
# 步骤1：解析PDF财报
python3 scripts/parse_financial_report.py \
  --input ./reports/公司2024年报.pdf \
  --output financial_data.json

# 步骤2：智能体分析财务数据，生成完整内容
# 智能体读取 financial_data.json，分析财务指标、业务结构
# 搜索竞争对手信息、客户故事等
# 生成完整的 analysis_content.json（包含所有文字分析部分）

# 步骤3：生成Word报告
python3 scripts/generate_word_report.py \
  --financial_data financial_data.json \
  --company_info company_info.json \
  --analysis_content analysis_content.json \
  --output 麦格米特投资报告.docx
```

### 示例2：基于Excel财务数据
```bash
# 步骤1：解析Excel文件
python3 scripts/parse_financial_report.py \
  --input ./data/财务数据.xlsx \
  --output financial_data.json

# 步骤2：智能体生成分析内容
# 智能体分析财务数据，生成 analysis_content.json

# 步骤3：生成报告
python3 scripts/generate_word_report.py \
  --financial_data financial_data.json \
  --company_info company_info.json \
  --analysis_content analysis_content.json \
  --output 投资报告.docx
```

### 示例3：智能体完整工作流
- **场景**：用户提供财报文件，需要生成完整的投资分析报告
- **执行方式**：智能体主导分析，脚本负责技术处理
- **工作流程**：
  1. 智能体读取财务数据JSON，分析公司财务状况
  2. 智能体搜索补充信息（竞争对手、客户故事、行业新闻）
  3. 智能体生成以下章节的完整内容：
     - 公司基本情况（basic_info_text）
     - 公司渊源故事（origin_story_text）
     - 主营业务详细描述（main_business_text）
     - 公司要点（company_points）- 3-5个核心投资逻辑
     - 公司客户（customers_text）
     - 竞争对比分析（competition_analysis）
     - 投资者关系问答（investor_qa）
     - AI投资建议（ai_investment_advice）
  4. 智能体将所有内容保存为 analysis_content.json
  5. 调用脚本生成Word文档
  6. 脚本整合财务数据和智能体生成的内容，输出完整的投资报告

**关键点**：
- 智能体负责所有分析和内容生成工作
- 脚本负责数据解析、表格生成、文档格式化
- 智能体生成的内容必须符合 [references/agent-content-format.md](references/agent-content-format.md) 的格式要求
- 充分利用智能体的分析能力，生成专业、客观、有说服力的投资分析内容

## 已知问题与修复记录（v2.5）

### 已修复问题

#### 1. 妙想 API 字段映射错误（v2.5 修复）
- **现象**：`revenue` 存的是增长率百分比，`net_profit` 存的是净利率
- **根因**：`_cn_to_en()` 子串匹配歧义
  - `'总营收'` 是 `'营业总收入同比增长率'` 的子串 → 增长率错误映射到 revenue
  - `'净利润'` 是 `'净利润/营业总收入(销售净利率)'` 的子串 → 净利率错误映射到 net_profit
- **修复方案**：
  1. `CN_TO_EN_FIELD_MAP` 中增长率/净利率字段移到最前面，长模式优先
  2. `_cn_to_en()` 增加特殊处理：检测"同比增长/增长率"关键词直接返回 revenue_growth
  3. 增加 `'营业总收入同比增长率'`、`'归属母公司股东的净利润同比增长率'` 等精确映射
- **预防**：新增字段时必须检查是否与已有字段有子串关系

#### 2. 分业务数据解析结构错误（v2.5 修复）
- **现象**：segment_data 为空，各业务表格无数据
- **根因**：妙想 API 返回的表格中"每行一个业务板块"，但原代码把它当成"每列一个板块"
- **修复方案**：重写 segment 解析逻辑
  1. 先找到 `主营构成` 列作为业务名称列
  2. 按行遍历，每行提取业务名称 + 收入/成本/毛利率
  3. 匹配列名时排除"增长率/同比/率"等干扰字段

#### 3. 报告期格式不统一（v2.5 修复）
- **现象**：妙想 API 返回 `"2025三季报"`、`"2025中报"`，报告生成器期望 `"2025"`
- **修复**：新增 `_normalize_period()` 函数，从报告期字符串中提取4位年份

#### 4. 估值分析格式错误（v2.5 修复）
- **现象**：报告显示 `[估值分析：财务数据格式错误]`
- **根因**：`float("5.543%")` 解析失败（revenue 值实际是百分比）
- **修复**：修复上游数据映射后自然解决

#### 5. 妙想 API 完全停用，切换 DataCenter API（v2.5 修复）
- **现象**：`mkapi2.dfcfs.com` 所有端点返回 302 重定向到 eastmoney.com
- **根因**：东方财富妙想 API 已停用/迁移
- **修复**：
  1. `mx_api_post()` 改用 `datacenter.eastmoney.com` API（`token` 作为 query 参数）
  2. 财务数据改用 `RPT_LICO_FN_CPD` 报表，新增 `_parse_datacenter_financial_data()` 解析
  3. 研报/新闻降级为 Jina 爬取东方财富

#### 6. 港股数据获取失败（v2.4 修复）
- **现象**：雪球被 Jina 阻断，港股估值/财务数据为空
- **修复方案**：
  1. 腾讯实时行情 API（`qt.gtimg.cn`）— 公司名、PB、总市值
  2. 新浪港股（Jina 抓取）— PE（最可靠）
  3. 注意 `detect_market()` 返回的 `code` 去掉了前缀0，需用 `prefix` 调 API

### 待改进项

| 改进项 | 优先级 | 方案 |
|--------|--------|------|
| 多报告期数据合并 | 🔴 高 | DataCenter API 按报告期返回，需合并为年度数据 |
| segment 解析健壮性 | 🟡 中 | 增加多种表格格式的适配，失败时自动降级到 Jina 爬取东方财富主营构成页 |
| 数据完整性验证 | 🟡 中 | 生成 Word 前自动检查所有必需字段，缺失则报错并提示补充 |
| 单元测试 | 🟡 中 | 对字段映射函数写测试用例 |
| Scrapling 集成 | 🟢 低 | 微信公众号文章抓取场景可替换 Jina |

### 字段映射规则（重要）

`_cn_to_en()` 匹配优先级（从高到低）：
1. 精确匹配（`cn_pattern == cn_name`）
2. 特殊处理：含"同比增长/增长率" → revenue_growth / net_profit_growth
3. 特殊处理：含"净利率/销售净利率" → net_margin
4. 子串匹配（按模式长度降序）

**添加新字段时必须注意**：
- 增长率字段必须排在对应基础字段前面
- 检查新字段名是否与已有字段有子串关系
- 如果有歧义，添加特殊处理逻辑
