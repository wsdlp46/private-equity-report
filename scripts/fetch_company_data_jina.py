"""
私募投资报告生成器 - 公司数据爬取脚本（OpenClaw v2.2 + 妙想 + AKShare）

数据源优先级：
1. 东方财富妙想（财务数据、估值对比、研报/评级）— 官方数据，最可靠
2. AKShare（A股股东信息、行情数据）— 开源，覆盖股东
3. 东方财富API + Jina（公司概况、A股估值）— 补充基础信息
4. 雪球（港股估值）— 港股补充

支持：
- A股（6位数字代码，如 002851）
- 港股（如 01810.HK）

环境变量：
- MX_APIKEY：东方财富妙想API Key（必须）
"""

import argparse
import json
import sys
import os
import subprocess
import re
from typing import Dict, Any, List, Optional


# ============================================================
# 工具函数
# ============================================================

def jina_fetch(url: str, timeout: int = 30) -> str:
    """使用 Jina AI 抓取网页内容"""
    try:
        result = subprocess.run(
            ['curl', '-s', '--max-time', str(timeout), f"https://r.jina.ai/{url}"],
            capture_output=True, text=True, timeout=timeout + 5
        )
        return result.stdout if result.returncode == 0 else ""
    except:
        return ""


def mx_api_post(endpoint: str, payload: dict, timeout: int = 30) -> dict:
    """调用东方财富DataCenter API (v2 - 替代已停用的妙想API)
    
    妙想API (mkapi2.dfcfs.com) 已停用，改用 datacenter.eastmoney.com
    """
    api_key = os.getenv("MX_APIKEY", "")
    if not api_key:
        return {"error": "MX_APIKEY not set"}
    
    # endpoint 映射到 reportName
    report_map = {
        "query": "RPT_LICO_FN_CPD",       # 财务数据
        "news-search": "RPT_RESEARCH_REPORT",  # 研报（暂用占位）
    }
    
    if endpoint not in report_map:
        # 尝试旧的dfcfs端点作为最终降级
        url = f"https://mkapi2.dfcfs.com/finskillshub/api/claw/{endpoint}"
        try:
            data = json.dumps(payload, ensure_ascii=False)
            result = subprocess.run(
                ['curl', '-s', '-X', 'POST', '--location', url,
                 '--header', 'Content-Type: application/json',
                 '--header', f'apikey: {api_key}',
                 '--data', data],
                capture_output=True, text=True, timeout=timeout
            )
            if result.returncode == 0 and result.stdout.strip():
                resp = json.loads(result.stdout)
                # 检测是否302重定向（API失效）
                if isinstance(resp, dict) and resp.get('message') == '' and not resp.get('success'):
                    print(f"⚠ 旧妙想API返回无效，跳过: {endpoint}")
                    return {}
                return resp
        except Exception as e:
            print(f"⚠ 妙想API({endpoint})调用失败: {e}")
        return {}
    
    report_name = report_map[endpoint]
    stock_code = payload.get('stock_code', '')
    
    # datacenter API 调用格式
    filter_str = f"(SECURITY_CODE%3D%22{stock_code}%22)"
    columns = "SECURITY_CODE,SECURITY_NAME_ABBR,TRADE_MARKET,REPORTDATE,TOTAL_OPERATE_INCOME,PARENT_NETPROFIT,WEIGHTAVG_ROE,YSTZ,SJLTZ,BPS,MGJYXJJE,XSMLL,YSHZ,SJLHZ,BASIC_EPS,DEDUCT_BASIC_EPS,ASSIGNDSCRPT,QDATE,DATATYPE,DATAYEAR,DATEMMDD"
    
    url = f"https://datacenter.eastmoney.com/securities/api/data/v1/get?reportName={report_name}&columns={columns}&token={api_key}&pageSize=30&filter={filter_str}&sortColumns=REPORTDATE&sortTypes=-1"
    
    try:
        result = subprocess.run(
            ['curl', '-s', '--location', url, '--max-time', str(timeout)],
            capture_output=True, text=True, timeout=timeout + 5
        )
        if result.returncode == 0 and result.stdout.strip():
            return json.loads(result.stdout)
    except Exception as e:
        print(f"⚠ DataCenter API调用失败: {e}")
    return {}


def detect_market(stock_code: str) -> tuple:
    """判断市场类型: (market, pure_code, full_prefix)"""
    code = stock_code.replace('.HK', '').replace('.hk', '').replace('HK', '')
    if stock_code.upper().endswith('.HK') or (len(code) == 5 and stock_code.upper().startswith('HK')):
        return ('HK', code.lstrip('0') if code.startswith('0') else code, code)
    elif code.startswith('6'):
        return ('SH', code, f'SH{code}')
    elif code.startswith(('0', '3')):
        return ('SZ', code, f'SZ{code}')
    elif len(code) == 5:
        return ('HK', code, code)
    else:
        return ('SZ', code, f'SZ{code}')


def merge_data(base: Dict, extra: Dict) -> Dict:
    """深度合并数据"""
    for key in extra:
        if key in base and isinstance(base[key], dict) and isinstance(extra[key], dict):
            base[key].update({k: v for k, v in extra[key].items() if v})
        elif key in base and isinstance(base[key], list) and extra[key]:
            if not base[key]:
                base[key] = extra[key]
        elif not base.get(key) and extra.get(key):
            base[key] = extra[key]
    return base


# ============================================================
# 数据源1: 东方财富妙想（财务数据 + 估值 + 研报/评级）
# ============================================================

# 中文字段名 → 英文字段名映射（报告生成器期望英文名）
CN_TO_EN_FIELD_MAP = {
    '营业收入增长率': 'revenue_growth',
    '营收增长率': 'revenue_growth',
    '营业总收入同比增长率': 'revenue_growth',
    '营业收入同比增长率': 'revenue_growth',
    '净利润增长率': 'net_profit_growth',
    '归属母公司股东的净利润同比增长率': 'net_profit_growth',
    '毛利率增长率': 'gross_margin_growth',
    '净利率增长率': 'net_margin_growth',
    '营业收入': 'revenue',
    '营业总收入': 'revenue',
    '总营收': 'revenue',
    '营业成本': 'cost',
    '营业总成本': 'cost',
    '总成本': 'cost',
    '销售毛利率': 'gross_margin',
    '毛利率': 'gross_margin',
    '销售净利率': 'net_margin',
    '净利率': 'net_margin',
    '净利润率': 'net_margin',
    '净利润': 'net_profit',
    '归母净利润': 'net_profit',
    '归属于母公司股东的净利润': 'net_profit',
    'ROE': 'roe',
    '净资产收益率': 'roe',
    'EPS': 'eps',
    '每股收益': 'eps',
}


# 按长度降序排列，确保长模式先匹配（如"营业收入增长率"先于"营业收入"）
_CN_TO_EN_SORTED = sorted(CN_TO_EN_FIELD_MAP.items(), key=lambda x: len(x[0]), reverse=True)


def _cn_to_en(cn_name: str) -> str:
    """将中文字段名映射为英文，优先匹配最长模式"""
    # 精确匹配
    for cn_pattern, en_field in _CN_TO_EN_SORTED:
        if cn_pattern == cn_name:
            return en_field
    
    # 包含匹配（按长度降序）
    # 特殊处理复合字段名
    if '同比增长' in cn_name or '增长率' in cn_name:
        if '营业总' in cn_name or '营收' in cn_name or '收入' in cn_name:
            return 'revenue_growth'
        if '净利' in cn_name:
            return 'net_profit_growth'
    
    if '净利率' in cn_name or '销售净利率' in cn_name:
        return 'net_margin'
    
    for cn_pattern, en_field in _CN_TO_EN_SORTED:
        if cn_pattern in cn_name:
            return en_field
    return ''


def _parse_datacenter_financial_data(api_result: dict) -> tuple:
    """
    解析 DataCenter API 返回的财务数据，转换为标准格式。

    数据合并策略（赖总要求）：
    - 历年年报数据（如2019-2024年报）
    - 最新一期季报/快报（如2025三季报）作为最后一列

    返回: (financial_data_dict, report_periods_list)
    """
    # Datacenter API 字段名 → 标准英文字段名
    FIELD_MAP = {
        'TOTAL_OPERATE_INCOME': 'revenue',        # 营业总收入（营收）
        'PARENT_NETPROFIT': 'net_profit',          # 归母净利润
        'WEIGHTAVG_ROE': 'roe',                    # 加权ROE
        'YSTZ': 'revenue_growth',                  # 营收同比增长(%)
        'SJLTZ': 'net_profit_growth',              # 净利润同比增长(%)
        'XSMLL': 'gross_margin',                   # 销售毛利率(%)
        'BPS': 'bps',                              # 每股净资产
        'BASIC_EPS': 'eps',                        # 基本每股收益
    }

    financial_data = {}

    if not api_result.get('success'):
        return {}, []

    records = api_result.get('result', {}).get('data', [])
    if not records:
        return {}, []

    # 初始化各字段
    for field in FIELD_MAP.values():
        financial_data[field] = {}

    # 第一步：解析所有记录，按(年份, 月份)分类
    all_records = []  # [(year, month, period_label, rec), ...]
    for rec in records:
        report_date = rec.get('REPORTDATE', '')
        match = re.match(r'(\d{4})-(\d{2})-(\d{2})', str(report_date))
        if not match:
            continue
        year, month, day = match.groups()
        m = int(month)
        if m == 12:
            period_label = f"{year}年报"
        elif m == 9:
            period_label = f"{year}三季报"
        elif m == 6:
            period_label = f"{year}中报"
        elif m == 3:
            period_label = f"{year}一季报"
        else:
            period_label = f"{year}快报"
        all_records.append((int(year), m, period_label, rec))

    # 按年份降序、月份降序排序
    all_records.sort(key=lambda x: (x[0], x[1]), reverse=True)

    # 第二步：选择要保留的报告期
    # 规则：历年年报 + 最新一期非年报数据（季报/快报）
    selected_periods = []
    used_years = set()
    has_latest_quarterly = False

    for year, month, period_label, rec in all_records:
        if month == 12:
            # 年报：直接选取
            if period_label not in selected_periods:
                selected_periods.append(period_label)
                used_years.add(year)
        elif not has_latest_quarterly:
            # 最新一期季报/快报：只取一期
            if period_label not in selected_periods:
                selected_periods.append(period_label)
                has_latest_quarterly = True

    # 按年份降序排列
    selected_periods.sort(reverse=True)

    # 第三步：填充数据（只填充选中的报告期）
    for year, month, period_label, rec in all_records:
        if period_label not in selected_periods:
            continue

        for dc_field, en_field in FIELD_MAP.items():
            val = rec.get(dc_field)
            if val is None or val == '':
                continue

            # 如果已有该字段的数据，跳过（保留年报数据）
            if period_label in financial_data.get(en_field, {}):
                continue

            # 数值格式化
            if en_field in ('revenue', 'net_profit'):
                try:
                    financial_data[en_field][period_label] = f"{float(val)/1e8:.2f}"
                except (ValueError, TypeError):
                    pass
            elif en_field in ('revenue_growth', 'net_profit_growth'):
                # 增长率：转为百分比字符串（负增长率不限制，正增长率限制在1000%以内）
                try:
                    v = float(val)
                    if v >= -10000 and v <= 1000:
                        financial_data[en_field][period_label] = f"{v:.2f}%"
                except (ValueError, TypeError):
                    pass
            elif en_field == 'gross_margin':
                try:
                    v = float(val)
                    if 0 <= v <= 100:
                        financial_data[en_field][period_label] = f"{v:.2f}%"
                except (ValueError, TypeError):
                    pass
            else:
                try:
                    financial_data[en_field][period_label] = str(round(float(val), 4))
                except (ValueError, TypeError):
                    pass

    # 清理空字段
    for field in list(financial_data.keys()):
        if not financial_data[field]:
            del financial_data[field]

    return financial_data, selected_periods


def _normalize_period(period: str) -> tuple:
    """将报告期标准化为年份格式，并返回排序权重
    
    Returns:
        (year, weight) - 年份和排序权重（越大越详细）
    
    报告期优先级：年报(4) > 三季报(3) > 中报(2) > 一季报(1)
    """
    p = str(period).strip()
    m = re.match(r'(\d{4})', p)
    if not m:
        return (p, 0)
    year = m.group(1)
    
    weight = 0
    if '年报' in p or '年度' in p:
        weight = 4
    elif '三季' in p:
        weight = 3
    elif '中报' in p or '半年' in p:
        weight = 2
    elif '一季' in p or '季报' in p:
        weight = 1
    else:
        weight = 5  # 无后缀的纯年份（如"2024"）权重最高
    
    return (year, weight)


# 字段值类型规则：用于校验
_FIELD_VALUE_RULES = {
    'revenue': {'pattern': r'^\d+\.?\d*$', 'reject': r'%', 'min': 1, 'desc': '营收金额'},
    'cost': {'pattern': r'^\d+\.?\d*$', 'reject': r'%', 'min': 0.1, 'desc': '成本金额'},
    'net_profit': {'pattern': r'^-?\d+\.?\d*$', 'reject': r'%', 'desc': '净利润金额'},
    'gross_margin': {'pattern': r'\d', 'accept': r'%', 'desc': '毛利率百分比'},
    'net_margin': {'pattern': r'\d', 'accept': r'%', 'desc': '净利率百分比'},
    'revenue_growth': {'pattern': r'-?\d', 'accept': r'%', 'desc': '营收增长率'},
    'net_profit_growth': {'pattern': r'-?\d', 'accept': r'%', 'desc': '净利润增长率'},
}


def _validate_financial_data(financial_data: dict) -> list:
    """
    校验财务数据的字段值是否合理
    
    Returns:
        warnings: 警告信息列表
    """
    warnings = []
    
    for field, rules in _FIELD_VALUE_RULES.items():
        if field not in financial_data or not financial_data[field]:
            continue
        
        values = financial_data[field]
        if not isinstance(values, dict):
            continue
        
        for year, val in values.items():
            val_str = str(val).strip()
            
            # 检查是否含有拒绝的字符
            if 'reject' in rules and re.search(rules['reject'], val_str):
                warnings.append(f"⚠️  {field}({year})={val_str} 含有'{rules['reject']}'，疑似{rules['desc']}映射错误")
                continue
            
            # 检查最小值
            try:
                num_val = float(val_str.replace('%', ''))
                if 'min' in rules and abs(num_val) < rules['min']:
                    warnings.append(f"⚠️  {field}({year})={val_str} 数值过小，疑似{rules['desc']}映射错误")
            except ValueError:
                pass
    
    return warnings


def _parse_mx_table_to_dict(table: dict, name_map: dict) -> tuple:
    """
    解析妙想API返回的table数据为 {年份: 值} 格式
    
    多报告期合并策略：
    - 同一年份多个报告期（如2025一季报/中报/三季报），保留权重最高的
    - 权重：年报(5) > 三季报(3) > 中报(2) > 一季报(1)
    
    Returns:
        (data_dict, periods) - 数据字典和报告期列表
    """
    periods = table.get('headName', [])
    if not periods:
        return {}, []
    
    # 标准化年份+权重
    period_info = [_normalize_period(p) for p in periods]
    
    data = {}
    field_sources = {}  # en_name -> cn_name（记录来源，用于优先级判断）
    
    for key, vals in table.items():
        if key == 'headName' or key not in name_map:
            continue
        cn_name = name_map[key]
        en_name = _cn_to_en(cn_name)
        
        if en_name and vals:
            year_data = {}
            year_weights = {}  # 记录每个年份已存值的权重
            
            for i, val in enumerate(vals):
                if i >= len(period_info) or val is None:
                    continue
                val_str = str(val).strip()
                if not val_str:
                    continue
                
                # 清理单位后缀
                val_str = re.sub(r'[亿元]+$', '', val_str).strip()
                
                year, weight = period_info[i]
                
                # 合并策略：同一年份保留权重更高的
                if year not in year_data or weight > year_weights.get(year, 0):
                    year_data[year] = val_str
                    year_weights[year] = weight
            
            if year_data:
                # 优先级：非"单季度"字段 > "单季度"字段
                is_single_quarter = '单季度' in cn_name
                if en_name in data:
                    existing_is_sq = '单季度' in field_sources.get(en_name, '')
                    if is_single_quarter and not existing_is_sq:
                        # 已有累计值，不覆盖
                        continue
                    # 合并年份（累计值覆盖单季度值）
                    for y, v in year_data.items():
                        if y not in data[en_name] or (not is_single_quarter):
                            data[en_name][y] = v
                else:
                    data[en_name] = year_data
                    field_sources[en_name] = cn_name
    
    # 校验数据
    warnings = _validate_financial_data(data)
    for w in warnings:
        print(f"  {w}")
    
    return data, periods


def _derive_cost_from_revenue_margin(financial_data: dict) -> None:
    """如果缺少 cost 字段，从 revenue 和 gross_margin 推算"""
    if 'cost' in financial_data and financial_data['cost']:
        return
    
    revenue = financial_data.get('revenue', {})
    gross_margin = financial_data.get('gross_margin', {})
    
    if not revenue:
        return
    
    cost = {}
    for year, rev_val in revenue.items():
        try:
            rev = float(rev_val)
            if year in gross_margin:
                margin_str = str(gross_margin[year]).replace('%', '').strip()
                margin = float(margin_str)
                if margin > 1:  # 百分比形式 (如 25.3)
                    margin = margin / 100
                cost[year] = str(round(rev * (1 - margin), 2))
            else:
                # 无毛利率数据，无法推算
                cost[year] = ''
        except (ValueError, TypeError):
            cost[year] = ''
    
    if cost:
        financial_data['cost'] = cost
        print(f"  → 已从营收和毛利率推算营业成本")


def _fill_growth_rates(financial_data: dict) -> None:
    """自动计算缺失的增长率字段和净利率"""
    # revenue_growth
    if 'revenue_growth' not in financial_data or not financial_data['revenue_growth']:
        revenue = financial_data.get('revenue', {})
        if len(revenue) >= 2:
            years = sorted(revenue.keys())
            growth = {}
            for i in range(1, len(years)):
                try:
                    prev = float(revenue[years[i-1]])
                    curr = float(revenue[years[i]])
                    if prev > 0:
                        growth[years[i]] = f"{((curr - prev) / prev) * 100:.2f}%"
                except (ValueError, TypeError):
                    pass
            if growth:
                financial_data['revenue_growth'] = growth
                print(f"  → 已自动计算营收增长率")
    
    # net_profit_growth
    if 'net_profit_growth' not in financial_data or not financial_data['net_profit_growth']:
        net_profit = financial_data.get('net_profit', {})
        if len(net_profit) >= 2:
            years = sorted(net_profit.keys())
            growth = {}
            for i in range(1, len(years)):
                try:
                    prev = float(net_profit[years[i-1]])
                    curr = float(net_profit[years[i]])
                    if prev > 0:
                        growth[years[i]] = f"{((curr - prev) / prev) * 100:.2f}%"
                except (ValueError, TypeError):
                    pass
            if growth:
                financial_data['net_profit_growth'] = growth
                print(f"  → 已自动计算净利润增长率")
    
    # net_margin（净利率 = 净利润 / 营收）
    if 'net_margin' not in financial_data or not financial_data['net_margin']:
        revenue = financial_data.get('revenue', {})
        net_profit = financial_data.get('net_profit', {})
        if revenue and net_profit:
            margin = {}
            for period in revenue:
                try:
                    rev = float(revenue[period])
                    profit = net_profit.get(period)
                    if rev > 0 and profit is not None:
                        margin[period] = f"{(float(profit) / rev) * 100:.2f}%"
                except (ValueError, TypeError):
                    pass
            if margin:
                financial_data['net_margin'] = margin
                print(f"  → 已自动计算净利率")
    
    # net_margin_growth（净利率增长率）
    if 'net_margin_growth' not in financial_data or not financial_data['net_margin_growth']:
        net_margin = financial_data.get('net_margin', {})
        if len(net_margin) >= 2:
            periods = sorted(net_margin.keys())
            growth = {}
            for i in range(1, len(periods)):
                try:
                    prev_val = net_margin[periods[i-1]].rstrip('%')
                    curr_val = net_margin[periods[i]].rstrip('%')
                    prev = float(prev_val)
                    curr = float(curr_val)
                    # 计算净利率的变动（百分点）
                    growth[periods[i]] = f"{(curr - prev):.2f}个百分点"
                except (ValueError, TypeError):
                    pass
            if growth:
                financial_data['net_margin_growth'] = growth
                print(f"  → 已自动计算净利率增长率")
    
    # 删除2018年数据（赖总要求从2019年开始）
    for field in financial_data:
        if isinstance(financial_data[field], dict) and '2018年报' in financial_data[field]:
            del financial_data[field]['2018年报']
    
    # 同步删除report_periods中的2018年
    if 'report_periods' in financial_data:
        financial_data['report_periods'] = [p for p in financial_data['report_periods'] if p != '2018年报']


def fetch_with_mx_data(stock_code: str, **kwargs) -> Dict[str, Any]:
    """使用妙想金融数据API获取财务指标和估值"""
    market, code, prefix = detect_market(stock_code)
    
    data = {
        "financial_data": {},
        "valuation_data": {},
        "segment_data": {},
        "competitors": []
    }
    
    # 妙想query需要公司名称（非代码）
    query_name = kwargs.get('company_name', '')
    if not query_name:
        query_name = kwargs.get('basic_name', code)
    
    # 1. 查询整体财务指标（营收/成本/利润/毛利率等）- 查询最近5年+最新季报
    print(f"  查询财务指标: {query_name}...")
    # 使用 DataCenter API（替代已停用的妙想API）
    result = mx_api_post("query", {"stock_code": code})
    if result and not result.get('error') and result.get('success'):
        try:
            fin, periods = _parse_datacenter_financial_data(result)
            if periods:
                fin['report_periods'] = periods[:6]
            
            data['financial_data'] = fin
            print(f"✓ DataCenter API: 获取财务数据成功 ({len(fin)}项: {list(fin.keys())})")
        except Exception as e:
            print(f"⚠ DataCenter 财务数据解析失败: {e}")
    else:
        print(f"⚠ DataCenter API: 财务数据获取失败或返回空")
    
    # 2. 查询分业务数据（各业务板块的营收/成本）
    print(f"  查询分业务数据: {query_name}...")
    for query_suffix in [f"{query_name}分业务营业收入", f"{query_name}各业务收入占比", f"{query_name}主营业务收入构成"]:
        result = mx_api_post("query", {"toolQuery": query_suffix})
        if result and not result.get('error'):
            try:
                tables = result.get('data', {}).get('data', {}).get('searchDataResultDTO', {}).get('dataTableDTOList', [])
                if tables:
                    segments = []
                    for t in tables:
                        table = t.get('table', {})
                        name_map = t.get('nameMap', {})
                        
                        head = table.get('headName', [])
                        if not head:
                            continue
                        
                        # 构建列索引 → 英文字段的映射
                        col_map = {}  # col_index -> (en_field, cn_name)
                        for key, cn_name in name_map.items():
                            if key not in table:
                                continue
                            if '主营构成' in cn_name or '业务名称' in cn_name:
                                col_map[key] = ('name', cn_name)
                            elif '收入' in cn_name and '成本' not in cn_name and '占比' not in cn_name and '利润' not in cn_name and '增长' not in cn_name and '同比' not in cn_name:
                                col_map[key] = ('revenue', cn_name)
                            elif '成本' in cn_name and '占比' not in cn_name and '利润' not in cn_name and '增长' not in cn_name:
                                col_map[key] = ('cost', cn_name)
                            elif '毛利率' in cn_name and '增长' not in cn_name:
                                col_map[key] = ('gross_margin', cn_name)
                            elif '占比' in cn_name and '成本' not in cn_name and '利润' not in cn_name:
                                col_map[key] = ('ratio', cn_name)
                        
                        # 找到 name 列，确定行数
                        name_col_key = None
                        for key, (en_field, _) in col_map.items():
                            if en_field == 'name':
                                name_col_key = key
                                break
                        
                        if not name_col_key:
                            continue
                        
                        name_vals = table.get(name_col_key, [])
                        if not name_vals:
                            continue
                        
                        for row_idx, raw_name in enumerate(name_vals):
                            if raw_name is None:
                                continue
                            seg_name = str(raw_name).strip()
                            if not seg_name:
                                continue
                            # 跳过汇总行
                            if any(skip in seg_name for skip in ['合计', '总计', '汇总']):
                                continue
                            
                            segment = {
                                'segment_name': seg_name,
                                'revenue': {},
                                'ratio': {},
                                'cost': {},
                                'gross_margin': {},
                                'gross_margin_growth': {}
                            }
                            
                            for key, (en_field, _) in col_map.items():
                                if en_field == 'name':
                                    continue
                                vals = table.get(key, [])
                                if row_idx < len(vals):
                                    val = vals[row_idx]
                                    if val is not None and str(val).strip() and str(val).strip() != '-':
                                        val_str = str(val).strip()
                                        val_str = re.sub(r'[亿元]+$', '', val_str).strip()
                                        # 用 head 的第一个值作为年份（通常是报告期）
                                        if head:
                                            year, _ = _normalize_period(head[0])
                                            segment[en_field][year] = val_str
                            
                            if segment['revenue'] or segment['cost']:
                                segments.append(segment)
                    
                    if segments:
                        data['segment_data'] = {'segments': segments}
                        print(f"✓ 妙想: 获取分业务数据成功 ({len(segments)}个板块: {[s['segment_name'] for s in segments]})")
                        break
            except Exception as e:
                print(f"⚠ 妙想分业务数据解析失败: {e}")
                import traceback
                traceback.print_exc()
                continue
    
    # 3. 如果没拿到分业务，尝试从主营构成页面通过Jina获取
    if not data['segment_data'].get('segments'):
        print(f"  尝试东方财富F10获取分业务数据...")
        if market in ('SH', 'SZ'):
            # 优先用东方财富数据中心API获取主营构成
            segments = _fetch_segment_from_datacenter(code)
            if segments:
                data['segment_data'] = {'segments': segments}
                print(f"✓ DataCenter: 获取分业务数据成功 ({len(segments)}个板块: {[s['segment_name'] for s in segments]})")
            else:
                # 降级到Jina抓取
                print(f"  尝试Jina获取分业务数据...")
                page = jina_fetch(f"https://emweb.securities.eastmoney.com/PC_HSF10/BusinessAnalysis/Index?type=web&code={prefix}")
                if page:
                    segments = _parse_segment_from_jina(page)
                    if segments:
                        data['segment_data'] = {'segments': segments}
                        print(f"✓ Jina: 获取分业务数据成功 ({len(segments)}个板块)")
    
    # 4. 数据后处理：推算缺失字段
    fin = data['financial_data']
    if fin:
        _derive_cost_from_revenue_margin(fin)
        _fill_growth_rates(fin)
    
    # 4.5 如果revenue数据为空或异常，用AKShare作为fallback
    revenue = fin.get('revenue', {})
    has_valid_revenue = any(v and v != '0.00' and v != '-0.00' for v in revenue.values())
    if not has_valid_revenue:
        print(f"  ⚠ revenue数据异常，尝试AKShare作为fallback...")
        try:
            import akshare as ak
            df = ak.stock_financial_abstract_ths(symbol=code, indicator="按年度")
            if df is not None and not df.empty:
                ak_revenue = {}
                ak_cost = {}
                ak_gross_margin = {}
                ak_net_profit = {}
                ak_revenue_growth = {}
                ak_net_profit_growth = {}
                ak_roe = {}
                
                for _, row in df.iterrows():
                    period = str(row.get('报告期', ''))
                    if not period or not re.match(r'^\d{4}$', period):
                        continue
                    
                    rev = row.get('营业总收入')
                    if rev and str(rev) not in ('False', 'None', 'N/A', ''):
                        try:
                            # 处理单位：如果是亿直接用，如果是万需要转换
                            rev_str = str(rev)
                            if '亿' in rev_str:
                                ak_revenue[period] = rev_str.replace('亿', '').strip()
                            elif '万' in rev_str:
                                ak_revenue[period] = str(round(float(rev_str.replace('万', '').strip()) / 10000, 2))
                            else:
                                ak_revenue[period] = rev_str
                        except:
                            pass
                    
                    profit = row.get('净利润')
                    if profit and str(profit) not in ('False', 'None', 'N/A', ''):
                        try:
                            p_str = str(profit)
                            if '亿' in p_str:
                                ak_net_profit[period] = p_str.replace('亿', '').strip()
                            elif '万' in p_str:
                                ak_net_profit[period] = str(round(float(p_str.replace('万', '').strip()) / 10000, 2))
                            else:
                                ak_net_profit[period] = p_str
                        except:
                            pass
                    
                    gm = row.get('销售毛利率')
                    if gm and str(gm) not in ('False', 'None', 'N/A', ''):
                        ak_gross_margin[period] = str(gm)
                    
                    rg = row.get('营业总收入同比增长率')
                    if rg and str(rg) not in ('False', 'None', 'N/A', ''):
                        ak_revenue_growth[period] = str(rg)
                    
                    pg = row.get('净利润同比增长率')
                    if pg and str(pg) not in ('False', 'None', 'N/A', ''):
                        ak_net_profit_growth[period] = str(pg)
                    
                    roe_val = row.get('净资产收益率')
                    if roe_val and str(roe_val) not in ('False', 'None', 'N/A', ''):
                        ak_roe[period] = str(roe_val)
                
                if ak_revenue:
                    fin['revenue'] = ak_revenue
                    print(f"  ✓ AKShare fallback: 获取 {len(ak_revenue)} 年营收数据")
                if ak_net_profit:
                    fin['net_profit'] = ak_net_profit
                if ak_gross_margin:
                    fin['gross_margin'] = ak_gross_margin
                if ak_revenue_growth:
                    fin['revenue_growth'] = ak_revenue_growth
                if ak_net_profit_growth:
                    fin['net_profit_growth'] = ak_net_profit_growth
                if ak_roe:
                    fin['roe'] = ak_roe
        except Exception as e:
            print(f"  ⚠ AKShare fallback失败: {e}")
    
    # 5. 查询估值对比
    print(f"  查询估值对比...")
    result = mx_api_post("query", {"toolQuery": f"{query_name}市盈率市净率总市值"})
    if result and not result.get('error'):
        try:
            tables = result.get('data', {}).get('data', {}).get('searchDataResultDTO', {}).get('dataTableDTOList', [])
            for t in tables:
                table = t.get('table', {})
                name_map = t.get('nameMap', {})
                for key, vals in table.items():
                    if key != 'headName' and key in name_map and vals:
                        cn = name_map[key]
                        if '市盈率' in cn:
                            data['valuation_data']['pe_ttm'] = vals[0]
                        elif '市净率' in cn:
                            data['valuation_data']['pb'] = vals[0]
                if data['valuation_data']:
                    break
            if data['valuation_data']:
                print(f"✓ 妙想: 获取估值 PE={data['valuation_data'].get('pe_ttm', 'N/A')}, PB={data['valuation_data'].get('pb', 'N/A')}")
        except Exception as e:
            print(f"⚠ 妙想估值解析失败: {e}")
    
    return data


def _parse_segment_from_jina(page_text: str) -> List[Dict[str, Any]]:
    """
    从Jina抓取的主营构成页面文本中解析分业务数据（多时期）
    
    东方财富主营构成格式（Markdown表格）：
    | 2025-06-30 | 主营构成 | 主营收入(元) | 收入比例 | 主营成本(元) | ... | 毛利率(%) |
    | 按行业分类 | 交通运输设备及电气制造业 | 3025亿 | 81.48% | 2409亿 | ... | 20.35% |
    """
    segments = []
    lines = page_text.split('\n')
    
    # 查找所有表头行（以日期开头的行，如"| 2025-06-30 |"）
    header_indices = []
    current_period = None
    for i, line in enumerate(lines):
        m = re.search(r'\|\s*(\d{4}-\d{2}-\d{2})\s*\|', line)
        if m and '主营构成' in line:
            header_indices.append((i, m.group(1)))
    
    if not header_indices:
        # 备选：找"毛利率"表头
        for i, line in enumerate(lines):
            if '毛利率' in line and ('主营收入' in line or '主营构成' in line):
                header_indices.append((i, 'latest'))
    
    if not header_indices:
        return segments
    
    # 解析每个表格
    for table_idx, (header_idx, period) in enumerate(header_indices):
        # 确定下一个表格的起始位置
        if table_idx + 1 < len(header_indices):
            end_idx = header_indices[table_idx + 1][0]
        else:
            end_idx = len(lines)
        
        # 解析这个表格的数据行
        for line in lines[header_idx + 1:end_idx]:
            line = line.strip()
            if not line or len(line) < 3:
                continue
            
            if re.match(r'^[\|\s\-]+$', line):
                continue
            
            parts = [p.strip() for p in line.split('|') if p.strip()]
            
            if len(parts) < 5:
                continue
            
            if re.match(r'^\d{4}-\d{2}', parts[0]):
                continue
            
            seg_name = ''
            start_idx = 0
            for idx, p in enumerate(parts):
                if any(skip in p for skip in ['按行业', '按产品', '按地区', '分类']):
                    continue
                if p and not re.match(r'^[\d\.\-%亿万千万元]+$', p):
                    seg_name = p
                    start_idx = idx
                    break
            
            if not seg_name:
                continue
            
            if any(skip in seg_name for skip in ['合计', '总计', '汇总']):
                continue
            
            # 查找是否已有同名板块
            existing = None
            for s in segments:
                if s['segment_name'] == seg_name:
                    existing = s
                    break
            
            if not existing:
                existing = {
                    'segment_name': seg_name,
                    'revenue': {},
                    'ratio': {},
                    'cost': {},
                    'gross_margin': {},
                    'gross_margin_growth': {}
                }
                segments.append(existing)
            
            # 解析数值
            num_parts = [p for p in parts[start_idx + 1:] if re.search(r'[\d]', p)]
            
            amounts = []
            percents = []
            
            for part in num_parts:
                clean = part.replace(',', '').replace('，', '').strip()
                if '亿' in clean or '万' in clean:
                    val = clean.replace('亿', '').replace('万', '').strip()
                    try:
                        val_f = float(val)
                        if '万' in clean:
                            val_f = val_f / 10000
                        amounts.append(str(round(val_f, 2)))
                    except ValueError:
                        pass
                elif '%' in clean:
                    pct = clean.replace('%', '').strip()
                    try:
                        percents.append(float(pct))
                    except ValueError:
                        pass
            
            # 存储到对应时期
            year = period[:4] if period != 'latest' else 'latest'
            if len(amounts) >= 1:
                existing['revenue'][year] = amounts[0]
            if len(amounts) >= 2:
                existing['cost'][year] = amounts[1]
            if percents:
                if len(percents) >= 2:
                    existing['ratio'][year] = f"{percents[0]}%"
                    existing['gross_margin'][year] = f"{percents[-1]}%"
                elif len(percents) == 1:
                    existing['gross_margin'][year] = f"{percents[0]}%"
    
    return segments


def fetch_with_mx_search(stock_code: str, company_name: str = "") -> Dict[str, Any]:
    """使用妙想搜索获取研报、评级、竞争分析"""
    market, code, prefix = detect_market(stock_code)
    search_name = company_name or code
    
    data = {
        "research_reports": [],
        "analyst_ratings": {},
        "competitive_analysis": "",
        "risk_factors": ""
    }
    
    # 1. 搜索最新研报和目标价
    print(f"  搜索研报/评级: {search_name}...")
    result = mx_api_post("news-search", {"query": f"{search_name} 最新研报 目标价 投资评级"})
    if result and not result.get('error'):
        try:
            items = result.get('data', {}).get('data', {}).get('llmSearchResponse', {}).get('data', [])
            reports = []
            target_prices = []
            ratings = []
            
            for item in items[:8]:
                title = item.get('title', '')
                ins = item.get('insName', '')
                date = item.get('date', '')[:10]
                rating = item.get('rating', '')
                content = item.get('content', '')[:500]
                
                if title and ins:
                    reports.append({
                        'title': title,
                        'institution': ins,
                        'date': date,
                        'rating': rating,
                        'summary': content[:200]
                    })
                
                # 提取目标价
                tp_match = re.search(r'目标价[：:为]\s*(\d+\.?\d*)\s*港', content)
                if tp_match:
                    target_prices.append(float(tp_match.group(1)))
                
                if rating:
                    ratings.append(rating)
            
            data['research_reports'] = reports
            
            # 计算一致预期
            if target_prices:
                data['analyst_ratings']['target_price_min'] = min(target_prices)
                data['analyst_ratings']['target_price_max'] = max(target_prices)
                data['analyst_ratings']['target_price_avg'] = round(sum(target_prices) / len(target_prices), 1)
            
            if ratings:
                # 统计评级
                buy_count = sum(1 for r in ratings if '买' in r or '优' in r.lower())
                data['analyst_ratings']['consensus'] = '买入' if buy_count > len(ratings) / 2 else '中性'
                data['analyst_ratings']['ratings_list'] = list(set(ratings))
            
            print(f"✓ 妙想搜索: 获取 {len(reports)} 篇研报, 目标价 {target_prices}")
        except Exception as e:
            print(f"⚠ 妙想研报解析失败: {e}")
    
    # 2. 搜索竞争分析
    print(f"  搜索竞争分析...")
    result = mx_api_post("news-search", {"query": f"{search_name} 竞争对手 市场份额 行业地位"})
    if result and not result.get('error'):
        try:
            items = result.get('data', {}).get('data', {}).get('llmSearchResponse', {}).get('data', [])
            if items:
                # 拼接前3条的竞争分析内容
                comp_text = '\n'.join([
                    f"【{item.get('insName', '')}】{item.get('content', '')[:300]}"
                    for item in items[:3]
                ])
                data['competitive_analysis'] = comp_text
                print(f"✓ 妙想搜索: 获取竞争分析 ({len(items)}条)")
        except Exception as e:
            print(f"⚠ 妙想竞争分析解析失败: {e}")
    
    # 3. 搜索风险因素
    print(f"  搜索风险因素...")
    result = mx_api_post("news-search", {"query": f"{search_name} 风险提示 投资风险"})
    if result and not result.get('error'):
        try:
            items = result.get('data', {}).get('data', {}).get('llmSearchResponse', {}).get('data', [])
            if items:
                risk_text = '\n'.join([
                    f"- {item.get('title', '')}: {item.get('content', '')[:150]}"
                    for item in items[:3]
                ])
                data['risk_factors'] = risk_text
                print(f"✓ 妙想搜索: 获取风险因素 ({len(items)}条)")
        except Exception as e:
            print(f"⚠ 妙想风险因素解析失败: {e}")
    
    return data


# ============================================================
# 数据源2: AKShare（A股股东 + 行情 + 财务）
# ============================================================

def fetch_with_akshare(stock_code: str) -> Dict[str, Any]:
    """使用 AKShare 获取数据（主要用股东信息）"""
    market, code, prefix = detect_market(stock_code)
    
    data = {
        "basic_info": {},
        "financial_data": {},
        "shareholder_data": [],
        "valuation_data": {},
        "segment_data": {}
    }
    
    if market in ('SH', 'SZ'):
        import akshare as ak
        
        # 1. 流通股东（AKShare独家优势）
        try:
            df = ak.stock_circulate_stock_holder(symbol=code)
            if df is not None and not df.empty:
                latest_date = df['截止日期'].max()
                latest = df[df['截止日期'] == latest_date].head(10)
                shareholders = []
                for _, row in latest.iterrows():
                    shareholders.append({
                        'name': str(row.get('股东名称', '')),
                        'shares': f"{row.get('持股数量', 0)/10000:.2f}万股",
                        'ratio': f"{row.get('占流通股比例', 0):.2f}%",
                        'change': ''
                    })
                data['shareholder_data'] = shareholders
                print(f"✓ AKShare: 获取股东信息成功 - {len(shareholders)}位")
        except Exception as e:
            print(f"⚠ AKShare 股东获取失败: {e}")
        
        # 2. 历史行情（估值参考）
        try:
            import datetime
            end_date = datetime.datetime.now().strftime('%Y%m%d')
            start_date = (datetime.datetime.now() - datetime.timedelta(days=30)).strftime('%Y%m%d')
            df = ak.stock_zh_a_hist(symbol=code, period="daily", start_date=start_date, end_date=end_date, adjust="qfq")
            if df is not None and not df.empty:
                latest = df.iloc[-1]
                data['valuation_data']['current_price'] = str(latest.get('收盘', ''))
                data['valuation_data']['volume'] = str(latest.get('成交量', ''))
                print(f"✓ AKShare: 获取行情成功 - 最新价{latest.get('收盘', '')}")
        except Exception as e:
            print(f"⚠ AKShare 行情获取失败: {e}")
    
    return data


# ============================================================
# 数据源3: 东方财富API + Jina（公司概况 + A股估值）
# ============================================================

def fetch_basic_info(stock_code: str) -> Dict[str, Any]:
    """获取公司概况（东方财富API / 雪球）"""
    market, code, prefix = detect_market(stock_code)
    data = {"basic_info": {}, "valuation_data": {}}
    
    if market in ('SH', 'SZ'):
        # 东方财富公司概况API
        try:
            api_url = f"https://emweb.securities.eastmoney.com/PC_HSF10/CompanySurvey/CompanySurveyAjax?code={prefix}"
            result = subprocess.run(['curl', '-s', '--max-time', '15', api_url], capture_output=True, text=True, timeout=20)
            if result.returncode == 0 and result.stdout.strip():
                info = json.loads(result.stdout)
                survey = info.get('jbzl', info.get('CompanySurvey', {}))
                if survey:
                    data['basic_info'] = {
                        "company_name": survey.get('gsmc', ''),
                        "industry": survey.get('sshy', '') or survey.get('sszjhhy', ''),
                        "main_business": (survey.get('gsjj', '') or '').strip()[:300],
                        "listing_date": survey.get('ssrq', ''),
                        "registered_capital": survey.get('zczb', ''),
                        "chairman": survey.get('zjl', '') or survey.get('frdb', ''),
                        "website": survey.get('gswz', ''),
                        "stock_code": code
                    }
                    print(f"✓ 东方财富: 获取公司概况 - {data['basic_info']['company_name']}")
        except:
            pass
        
        # A股估值数据（补充妙想未覆盖的字段）
        page = jina_fetch(f"https://emweb.securities.eastmoney.com/pc_hsf10/pages/index.html?type=web&code={prefix}")
        if page:
            pe_match = re.search(r'市盈率.*?静.*?(\d+\.?\d*)', page)
            pb_match = re.search(r'市净率.*?(\d+\.?\d*)', page)
            cap_match = re.search(r'总市值.*?(\d+\.?\d*)亿', page)
            if pe_match and 'pe_ttm' not in data['valuation_data']:
                data['valuation_data']['pe_static'] = pe_match.group(1)
            if pb_match and 'pb' not in data['valuation_data']:
                data['valuation_data']['pb'] = pb_match.group(1)
            if cap_match:
                data['valuation_data']['market_cap'] = cap_match.group(1)
            if pe_match or pb_match:
                print(f"✓ 东方财富: 获取估值 PE={data['valuation_data'].get('pe_static', 'N/A')}")
    
    elif market == 'HK':
        data['basic_info']['market'] = 'HK'
        data['basic_info']['stock_code'] = code
        
        # 方案1: 腾讯港股实时行情（最稳定，免费无限制）
        try:
            result = subprocess.run(
                ['curl', '-s', '--max-time', '10', f'https://qt.gtimg.cn/q=r_hk{prefix}'],
                capture_output=True, timeout=15
            )
            if result.returncode == 0 and result.stdout:
                raw = result.stdout.decode('gbk', errors='replace').strip()
                data_str = raw.split('="', 1)[1].rstrip('"') if '="' in raw else ''
                fields = data_str.split('~')
                
                if len(fields) >= 51:
                    company_name = fields[1] if len(fields) > 1 else ''
                    current_price = fields[3] if len(fields) > 3 else ''
                    
                    if company_name:
                        data['basic_info']['company_name'] = company_name
                    
                    # 腾讯港股字段映射
                    # [44] = 总市值(亿元HKD), [50] = PB
                    try:
                        pb_val = fields[50] if len(fields) > 50 else ''
                        if pb_val and pb_val != '0' and pb_val != '-':
                            data['valuation_data']['pb'] = pb_val
                        
                        # 总市值（亿）
                        cap_val = fields[44] if len(fields) > 44 else ''
                        if cap_val and cap_val != '0':
                            try:
                                cap_float = float(cap_val)
                                if cap_float > 100000:
                                    cap_float = cap_float / 10000
                                data['valuation_data']['market_cap'] = str(round(cap_float, 2))
                            except ValueError:
                                pass
                    except (IndexError, ValueError):
                        pass
                    
                    print(f"✓ 腾讯: 获取港股行情 - {company_name} {current_price}")
        except Exception as e:
            print(f"⚠ 腾讯港股行情获取失败: {e}")
        
        # 方案2: 新浪港股（PE数据最可靠）
        if not data['valuation_data'].get('pe'):
            page = jina_fetch(f"https://stock.finance.sina.com.cn/hkstock/quotes/{prefix}.html")
            if page:
                pe_match = re.search(r'市盈率\s*(\d+\.?\d*)', page)
                pb_match = re.search(r'市净率\s*(\d+\.?\d*)', page)
                cap_match = re.search(r'总市值\s*(\d+\.?\d*)\s*亿', page)
                name_match = re.search(r'公司名称[：:\s]*([^\s<]+)', page)
                
                if pe_match:
                    data['valuation_data']['pe'] = pe_match.group(1)
                    print(f"✓ 新浪: 获取港股 PE={pe_match.group(1)}")
                if pb_match and not data['valuation_data'].get('pb'):
                    data['valuation_data']['pb'] = pb_match.group(1)
                if cap_match and not data['valuation_data'].get('market_cap'):
                    data['valuation_data']['market_cap'] = cap_match.group(1)
                if name_match and not data['basic_info'].get('company_name'):
                    data['basic_info']['company_name'] = name_match.group(1)
        
        # 方案3: Jina 抓取东方财富港股行情页（补充估值数据）
        if not data['valuation_data'].get('pe'):
            page = jina_fetch(f"https://quote.eastmoney.com/hk/{prefix}.html")
            if page:
                pe_match = re.search(r'市盈率[：:\s]*(\d+\.?\d*)', page)
                pb_match = re.search(r'市净率[：:\s]*(\d+\.?\d*)', page)
                cap_match = re.search(r'总市值[：:\s]*(\d+\.?\d*)\s*亿', page)
                
                if pe_match:
                    data['valuation_data']['pe'] = pe_match.group(1)
                if pb_match and not data['valuation_data'].get('pb'):
                    data['valuation_data']['pb'] = pb_match.group(1)
                if cap_match and not data['valuation_data'].get('market_cap'):
                    data['valuation_data']['market_cap'] = cap_match.group(1)
                
                if pe_match or pb_match:
                    print(f"✓ 东方财富: 获取港股估值 PE={data['valuation_data'].get('pe', 'N/A')}")
    
    return data


def _fetch_segment_from_datacenter(code: str) -> list:
    """从东方财富数据中心获取主营构成数据（多期年报）"""
    import requests
    segments_by_name = {}  # {业务名: {revenue: {}, ratio: {}, cost: {}, gross_margin: {}}}
    url = "https://datacenter-web.eastmoney.com/api/data/v1/get"

    # 优先按业务类型取数据，如果没有再按产品取
    for mtype in [2, 1]:  # 2=按业务类型优先, 1=按产品（备用）
        try:
            params = {
                "reportName": "RPT_F10_FN_MAINOP",
                "columns": "ALL",
                "filter": f'(SECURITY_CODE="{code}")(MAINOP_TYPE="{mtype}")',
                "pageNumber": 1,
                "pageSize": 200,
                "sortTypes": -1,
                "sortColumns": "REPORT_DATE",
                "source": "WEB",
                "client": "WEB",
            }
            resp = requests.get(url, params=params, timeout=15)
            data = resp.json()
            if data.get("result") and data["result"].get("data"):
                items = data["result"]["data"]
                
                # 按(业务名, 年份)分组
                for item in items:
                    name = item.get("ITEM_NAME", "")
                    if not name:
                        continue
                    if any(skip in name for skip in ["合计", "总计", "汇总"]):
                        continue
                    
                    date = item.get("REPORT_DATE", "")[:10]
                    year = date[:4]
                    
                    # 只取年报数据（12月31日）+ 2019年之后的
                    month = date[5:7]
                    if month != "12":
                        continue
                    if year < "2019":
                        continue
                    
                    income = item.get("MAIN_BUSINESS_INCOME", 0)
                    ratio = item.get("MBI_RATIO", 0)
                    gross = item.get("GROSS_RPOFIT_RATIO", 0)
                    cost = item.get("MAIN_BUSINESS_COST", 0)
                    
                    if name not in segments_by_name:
                        segments_by_name[name] = {
                            "revenue": {},
                            "ratio": {},
                            "cost": {},
                            "gross_margin": {},
                            "gross_margin_growth": {}
                        }
                    
                    seg = segments_by_name[name]
                    if income:
                        seg["revenue"][year] = str(round(income / 1e8, 2))
                    if ratio:
                        seg["ratio"][year] = f"{ratio * 100:.1f}%"
                    if cost:
                        seg["cost"][year] = str(round(cost / 1e8, 2))
                    if gross:
                        seg["gross_margin"][year] = f"{gross * 100:.1f}%"
        except Exception:
            continue
        
        # 只要取到一种数据就停止
        if segments_by_name:
            break
    
    # 转换为列表格式（只保留有收入的板块）
    segments = []
    for name, data_dict in segments_by_name.items():
        if data_dict.get("revenue"):
            # 检查是否有实际收入（非0）
            has_income = any(float(v) > 0 for v in data_dict["revenue"].values())
            if has_income:
                segments.append({
                    "segment_name": name,
                    **data_dict
                })
    
    return segments


# ============================================================
# 主函数
# ============================================================

def main():
    parser = argparse.ArgumentParser(description='公司数据爬取（妙想 + AKShare + Jina）')
    parser.add_argument('--stock_code', required=True, help='股票代码（A股6位/港股如01810.HK）')
    parser.add_argument('--company_name', help='公司名称（可选，用于妙想搜索）')
    parser.add_argument('--output', required=True, help='输出JSON文件路径')
    parser.add_argument('--skip_mx', action='store_true', help='跳过妙想API（降级模式）')
    
    args = parser.parse_args()
    stock_code = args.stock_code
    market, code, prefix = detect_market(stock_code)
    company_name = args.company_name or ''
    
    # 检查MX_APIKEY
    mx_key = os.getenv("MX_APIKEY", "")
    use_mx = bool(mx_key) and not args.skip_mx
    if not mx_key:
        print("⚠ MX_APIKEY 未设置，将跳过妙想数据源，使用AKShare+Jina")
    
    print(f"{'='*60}")
    print(f"开始爬取 [{market}] {code} 的数据...")
    print(f"数据源: {'妙想+AKShare+Jina' if use_mx else 'AKShare+Jina(降级)'}")
    print(f"{'='*60}")
    
    all_data = {
        "basic_info": {},
        "financial_data": {},
        "shareholder_data": [],
        "valuation_data": {},
        "segment_data": {},
        "research_reports": [],
        "analyst_ratings": {},
        "competitive_analysis": "",
        "risk_factors": "",
        "customers": [],
        "competitors": []
    }
    
    # Step 1: 公司概况（最快，确定公司名称）
    print("\n[1/5] 公司概况...")
    basic_data = fetch_basic_info(stock_code)
    all_data = merge_data(all_data, basic_data)
    
    # Step 2: 妙想财务数据 + 估值（最权威）
    if use_mx:
        mx_search_name = company_name or all_data['basic_info'].get('company_name', code)
        print(f"\n[2/5] 妙想金融数据 ({mx_search_name})...")
        mx_data = fetch_with_mx_data(stock_code, company_name=company_name, basic_name=mx_search_name)
        all_data = merge_data(all_data, mx_data)
    else:
        print(f"\n[2/5] 跳过妙想金融数据")
    
    # Step 3: AKShare 股东 + 行情（独家优势）
    print(f"\n[3/5] AKShare 数据...")
    ak_data = fetch_with_akshare(stock_code)
    all_data = merge_data(all_data, ak_data)
    
    # Step 4: 妙想搜索（研报/评级/竞争分析）
    if use_mx:
        search_name = company_name or all_data['basic_info'].get('company_name', code)
        print(f"\n[4/5] 妙想搜索: {search_name}...")
        mx_search = fetch_with_mx_search(stock_code, search_name)
        all_data = merge_data(all_data, mx_search)
    else:
        print(f"\n[4/5] 跳过妙想搜索")
    
    # Step 5: 整理输出
    print(f"\n[5/5] 整理输出...")
    
    # 计算毛利率/净利率增长率（从 margin 数据推算）
    fd = all_data.get('financial_data', {})
    for margin_key, growth_key in [('gross_margin', 'gross_margin_growth'), ('net_margin', 'net_margin_growth')]:
        if not fd.get(growth_key):
            margins = fd.get(margin_key, {})
            if margins and len(margins) >= 2:
                sorted_years = sorted(margins.keys())
                growth = {}
                for i in range(1, len(sorted_years)):
                    try:
                        prev = float(str(margins[sorted_years[i-1]]).replace('%', ''))
                        curr = float(str(margins[sorted_years[i]]).replace('%', ''))
                        if prev != 0:
                            growth[sorted_years[i]] = f"{round((curr - prev) / abs(prev) * 100, 2)}%"
                    except (ValueError, ZeroDivisionError):
                        pass
                if growth:
                    fd[growth_key] = growth
                    print(f"  ✓ 已计算 {growth_key}")
    
    # 计算分业务数据的毛利率增长率
    sd = all_data.get('segment_data', {})
    for seg in sd.get('segments', []):
        if not seg.get('gross_margin_growth'):
            margins = seg.get('gross_margin', {})
            if margins and len(margins) >= 2:
                sorted_years = sorted(margins.keys())
                growth = {}
                for i in range(1, len(sorted_years)):
                    try:
                        prev = float(str(margins[sorted_years[i-1]]).replace('%', ''))
                        curr = float(str(margins[sorted_years[i]]).replace('%', ''))
                        if prev != 0:
                            growth[sorted_years[i]] = f"{round((curr - prev) / abs(prev) * 100, 2)}%"
                    except (ValueError, ZeroDivisionError):
                        pass
                if growth:
                    seg['gross_margin_growth'] = growth
    
    # 合并同名业务板块（不同年份名字不同，如"光伏业务" vs "光伏相关产品"）
    sd = all_data.get('segment_data', {})
    segments = sd.get('segments', [])
    if segments:
        merged = {}
        for seg in segments:
            name = seg.get('segment_name', '')
            # 标准化名称
            norm_name = name
            for pattern, replacement in [
                ('太阳能电池、组件及相关', '光伏'),
                ('高纯晶硅、化工及相关', '光伏'),
                ('光伏电力及相关', '光伏'),
                ('光伏电力', '光伏'),
                ('光伏相关产品', '光伏'),
                ('饲料、食品及相关', '农牧'),
                ('合并抵销', '合并抵销'),
            ]:
                if pattern in name:
                    norm_name = replacement + '业务'
                    break
            
            if norm_name not in merged:
                merged[norm_name] = seg.copy()
                merged[norm_name]['segment_name'] = norm_name
            else:
                # 合并年份数据
                for field in ['revenue', 'ratio', 'cost', 'gross_margin', 'gross_margin_growth']:
                    for year, val in seg.get(field, {}).items():
                        if year not in merged[norm_name].get(field, {}):
                            merged[norm_name].setdefault(field, {})[year] = val
        
        sd['segments'] = list(merged.values())
        print(f"  ✓ 业务板块合并: {len(segments)} → {len(merged)} 个")
    
    # 过滤掉收入为0的板块，以及年份不连续的板块（只保留主要分类）
    if sd.get('segments'):
        filtered = []
        all_years_set = set()
        for seg in sd['segments']:
            rev = seg.get('revenue', {})
            years = set(rev.keys())
            all_years_set.update(years)
        
        # 找到最多板块共享的年份集合
        for seg in sd['segments']:
            rev = seg.get('revenue', {})
            has_income = any(float(v) > 0 for v in rev.values() if v)
            if has_income:
                # 排除只有1年数据的板块（可能是不同数据源混入的）
                if len(rev) >= 2:
                    filtered.append(seg)
        
        sd['segments'] = filtered
        if filtered:
            print(f"  ✓ 有效业务板块: {len(filtered)} 个")
    
    # 清理空值
    for key in all_data:
        if isinstance(all_data[key], dict):
            all_data[key] = {k: v for k, v in all_data[key].items() if v}
    
    # 数据完整性校验
    print(f"\n正在校验数据完整性...")
    issues = []
    fd = all_data.get('financial_data', {})
    
    required_fin_fields = ['revenue', 'cost', 'gross_margin', 'net_profit']
    for f in required_fin_fields:
        if not fd.get(f):
            issues.append(f"❌ financial_data 缺少 {f}")
        else:
            # 检查值是否合理
            for year, val in fd[f].items():
                val_str = str(val)
                if f in ('revenue', 'cost', 'net_profit') and '%' in val_str:
                    issues.append(f"❌ {f}({year})='{val_str}' 含%，疑似映射错误")
                elif f in ('revenue', 'cost') and val_str.startswith('-'):
                    issues.append(f"⚠️  {f}({year})='{val_str}' 为负值，请确认")
    
    sd = all_data.get('segment_data', {})
    segments = sd.get('segments', [])
    if not segments:
        issues.append("⚠️  segment_data 为空，报告中分业务表格将无数据")
    else:
        for seg in segments:
            name = seg.get('segment_name', '?')
            if not seg.get('revenue'):
                issues.append(f"⚠️  业务板块 '{name}' 缺少 revenue 数据")
    
    if not all_data.get('shareholder_data'):
        issues.append("⚠️  shareholder_data 为空")
    
    if issues:
        print(f"\n⚠️  数据校验发现 {len(issues)} 个问题：")
        for issue in issues:
            print(f"  {issue}")
    else:
        print("✓ 数据完整性校验通过")
    
    with open(args.output, 'w', encoding='utf-8') as f:
        json.dump(all_data, f, ensure_ascii=False, indent=2)
    
    # 输出摘要
    print(f"\n{'='*60}")
    print(f"✅ 数据爬取完成!")
    print(f"  公司: {all_data['basic_info'].get('company_name', '未知')}")
    print(f"  市场: {market}")
    print(f"  财务: {len(all_data['financial_data'])}项")
    print(f"  估值: {list(all_data['valuation_data'].keys())}")
    print(f"  股东: {len(all_data['shareholder_data'])}位")
    print(f"  研报: {len(all_data['research_reports'])}篇")
    print(f"  目标价: {all_data['analyst_ratings'].get('target_price_min', '-')}~{all_data['analyst_ratings'].get('target_price_max', '-')}")
    if issues:
        print(f"  ⚠️  校验问题: {len(issues)}个（见上方）")
    print(f"  输出: {args.output}")
    print(f"{'='*60}")



if __name__ == '__main__':
    main()
