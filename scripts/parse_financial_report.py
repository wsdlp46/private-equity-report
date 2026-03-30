"""
私募投资报告生成器 - 财报解析脚本

功能：解析多种格式的财报文件（PDF/Excel/HTML/CSV），提取关键财务指标

支持格式：
- PDF: 使用pdfplumber解析
- Excel: 使用openpyxl解析
- HTML: 使用BeautifulSoup解析
- CSV: 使用pandas解析

输出格式：JSON文件，包含所有提取的财务指标
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, Any, Optional, Tuple
import re


def normalize_financial_unit(value: float, unit: str, target_unit: str = '亿元') -> Tuple[float, str]:
    """
    将财务数据转换为目标单位（默认亿元）

    Args:
        value: 原始数值
        unit: 原始单位（万元、亿元、元）
        target_unit: 目标单位（默认亿元）

    Returns:
        (转换后的数值, 目标单位)

    Raises:
        ValueError: 当单位无法识别时
    """
    # 标准化单位字符串
    unit = unit.lower().replace('元', '').replace(' ', '')

    if unit == '万' or unit == '万元':
        return value / 10000, target_unit
    elif unit == '' or unit == '亿' or unit == '亿元' or unit == target_unit:
        return value, target_unit
    else:
        raise ValueError(f'无法识别的财务数据单位: {unit}')


def parse_financial_value_with_unit(value_str: str, default_unit: str = '亿元') -> Tuple[float, str]:
    """
    解析带单位的财务数值字符串

    Args:
        value_str: 数值字符串，如 "67.54亿元"、"25.21万元"
        default_unit: 默认单位（当字符串中未明确单位时使用）

    Returns:
        (转换为亿元的数值, 单位)

    Examples:
        >>> parse_financial_value_with_unit("67.54亿元")
        (67.54, '亿元')
        >>> parse_financial_value_with_unit("252100万元")
        (25.21, '亿元')
    """
    value_str = value_str.strip().replace(',', '')

    # 尝试提取数值和单位
    match = re.match(r'^([\d.]+)([万亿]元?)?$', value_str)
    if match:
        value = float(match.group(1))
        unit = match.group(2) or default_unit
        return normalize_financial_unit(value, unit)

    # 如果没有匹配，尝试纯数值
    try:
        value = float(value_str)
        return value, default_unit
    except ValueError:
        return 0.0, default_unit


def parse_pdf(file_path: str) -> Dict[str, Any]:
    """
    解析PDF格式的财报

    Args:
        file_path: PDF文件路径

    Returns:
        包含财务指标的字典
    """
    try:
        import pdfplumber
    except ImportError:
        raise ImportError("需要安装pdfplumber: pip install pdfplumber")

    data = {
        "basic_info": {},
        "financial_data": {},
        "segment_data": {},
        "shareholder_data": [],
        "rd_data": {}
    }

    with pdfplumber.open(file_path) as pdf:
        full_text = ""
        for page in pdf.pages:
            full_text += page.extract_text() + "\n"

        # 提取基本信息
        data["basic_info"] = extract_basic_info(full_text)

        # 提取财务数据
        data["financial_data"] = extract_financial_metrics(full_text)

        # 提取分业务数据
        data["segment_data"] = extract_segment_data(full_text)

        # 提取股东信息
        data["shareholder_data"] = extract_shareholders(full_text)

        # 提取研发数据
        data["rd_data"] = extract_rd_data(full_text)

    return data


def parse_excel(file_path: str) -> Dict[str, Any]:
    """
    解析Excel格式的财报

    Args:
        file_path: Excel文件路径

    Returns:
        包含财务指标的字典
    """
    try:
        import openpyxl
    except ImportError:
        raise ImportError("需要安装openpyxl: pip install openpyxl")

    data = {
        "basic_info": {},
        "financial_data": {},
        "segment_data": {},
        "shareholder_data": [],
        "rd_data": {}
    }

    wb = openpyxl.load_workbook(file_path)

    # 遍历所有工作表
    for sheet_name in wb.sheetnames:
        sheet = wb[sheet_name]

        # 提取文本内容用于解析
        sheet_text = []
        for row in sheet.iter_rows(values_only=True):
            row_text = [str(cell) if cell is not None else "" for cell in row]
            sheet_text.append("  ".join(row_text))

        full_text = "\n".join(sheet_text)

        # 根据工作表名称判断内容类型
        if "股东" in sheet_name or "股权" in sheet_name:
            data["shareholder_data"] = extract_shareholders_from_sheet(sheet)
        elif "业务" in sheet_name or "分部" in sheet_name:
            data["segment_data"] = extract_segment_data(full_text)
        elif "研发" in sheet_name:
            data["rd_data"] = extract_rd_data(full_text)

        # 提取基本财务数据
        if not data["financial_data"]:
            data["financial_data"] = extract_financial_metrics(full_text)

        if not data["basic_info"]:
            data["basic_info"] = extract_basic_info(full_text)

    return data


def parse_html(file_path: str) -> Dict[str, Any]:
    """
    解析HTML格式的财报

    Args:
        file_path: HTML文件路径

    Returns:
        包含财务指标的字典
    """
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        raise ImportError("需要安装beautifulsoup4: pip install beautifulsoup4")

    with open(file_path, 'r', encoding='utf-8') as f:
        html_content = f.read()

    soup = BeautifulSoup(html_content, 'html.parser')

    # 提取文本
    full_text = soup.get_text(separator='\n')

    data = {
        "basic_info": extract_basic_info(full_text),
        "financial_data": extract_financial_metrics(full_text),
        "segment_data": extract_segment_data(full_text),
        "shareholder_data": extract_shareholders(full_text),
        "rd_data": extract_rd_data(full_text)
    }

    return data


def parse_csv(file_path: str) -> Dict[str, Any]:
    """
    解析CSV格式的财报

    Args:
        file_path: CSV文件路径

    Returns:
        包含财务指标的字典
    """
    try:
        import pandas as pd
    except ImportError:
        raise ImportError("需要安装pandas: pip install pandas")

    df = pd.read_csv(file_path)

    data = {
        "basic_info": {},
        "financial_data": {},
        "segment_data": {},
        "shareholder_data": [],
        "rd_data": {}
    }

    # 将DataFrame转换为文本进行解析
    csv_text = df.to_string()

    data["financial_data"] = extract_financial_metrics(csv_text)
    data["basic_info"] = extract_basic_info(csv_text)

    return data


def extract_basic_info(text: str) -> Dict[str, Any]:
    """
    从文本中提取公司基本信息

    Args:
        text: 财报文本内容

    Returns:
        包含基本信息的字典
    """
    info = {}

    # 提取股票代码（匹配6位数字）
    code_pattern = r'(?:股票代码|证券代码|代码)[:：]\s*([0-9]{6})'
    code_match = re.search(code_pattern, text)
    if code_match:
        info["stock_code"] = code_match.group(1)

    # 提取公司名称
    name_patterns = [
        r'(?:公司名称|公司全称|公司简称)[:：]\s*([^\n\r]{2,20})',
        r'([^\n\r]{2,10})股份有限公司'
    ]
    for pattern in name_patterns:
        match = re.search(pattern, text)
        if match:
            info["company_name"] = match.group(1).strip()
            break

    # 提取主营业务
    business_pattern = r'(?:主营业务|经营范围)[:：]\s*([^\n\r]{10,200})'
    business_match = re.search(business_pattern, text)
    if business_match:
        info["main_business"] = business_match.group(1).strip()

    return info


def extract_financial_metrics(text: str) -> Dict[str, Any]:
    """
    从文本中提取关键财务指标

    Args:
        text: 财报文本内容

    Returns:
        包含财务指标的字典
    """
    metrics = {}

    # 营业收入相关
    revenue_patterns = [
        r'(?:营业收入|营业总收入|收入总额)[:：]\s*([0-9,]+(?:\.[0-9]+)?)\s*(?:元|万元|亿元)',
        r'营业收入\s+([0-9,]+(?:\.[0-9]+)?)'
    ]

    # 营业成本
    cost_patterns = [
        r'(?:营业成本|成本总额)[:：]\s*([0-9,]+(?:\.[0-9]+)?)\s*(?:元|万元|亿元)',
        r'营业成本\s+([0-9,]+(?:\.[0-9]+)?)'
    ]

    # 净利润
    profit_patterns = [
        r'(?:净利润|归属母公司所有者净利润)[:：]\s*([0-9,]+(?:\.[0-9]+)?)\s*(?:元|万元|亿元)',
        r'净利润\s+([0-9,]+(?:\.[0-9]+)?)'
    ]

    # 毛利率
    gross_margin_patterns = [
        r'(?:毛利率|销售毛利率)[:：]\s*([0-9.]+)%',
        r'毛利率\s+([0-9.]+)%'
    ]

    # 净利率
    net_margin_patterns = [
        r'(?:净利率|销售净利率)[:：]\s*([0-9.]+)%',
        r'净利率\s+([0-9.]+)%'
    ]

    # 营业收入增长率
    revenue_growth_patterns = [
        r'(?:营业收入增长率|收入增长率)[:：]\s*([-]?[0-9.]+)%',
        r'收入增长率\s+([-]?[0-9.]+)%'
    ]

    # 净利润增长率
    profit_growth_patterns = [
        r'(?:净利润增长率|利润增长率)[:：]\s*([-]?[0-9.]+)%',
        r'净利润增长率\s+([-]?[0-9.]+)%'
    ]

    # 提取指标
    if revenue_patterns:
        for pattern in revenue_patterns:
            match = re.search(pattern, text)
            if match:
                metrics["revenue"] = match.group(1).replace(',', '')
                break

    if cost_patterns:
        for pattern in cost_patterns:
            match = re.search(pattern, text)
            if match:
                metrics["cost"] = match.group(1).replace(',', '')
                break

    if profit_patterns:
        for pattern in profit_patterns:
            match = re.search(pattern, text)
            if match:
                metrics["net_profit"] = match.group(1).replace(',', '')
                break

    if gross_margin_patterns:
        for pattern in gross_margin_patterns:
            match = re.search(pattern, text)
            if match:
                metrics["gross_margin"] = match.group(1)
                break

    if net_margin_patterns:
        for pattern in net_margin_patterns:
            match = re.search(pattern, text)
            if match:
                metrics["net_margin"] = match.group(1)
                break

    if revenue_growth_patterns:
        for pattern in revenue_growth_patterns:
            match = re.search(pattern, text)
            if match:
                metrics["revenue_growth"] = match.group(1)
                break

    if profit_growth_patterns:
        for pattern in profit_growth_patterns:
            match = re.search(pattern, text)
            if match:
                metrics["profit_growth"] = match.group(1)
                break

    return metrics


def extract_segment_data(text: str) -> Dict[str, Any]:
    """
    从文本中提取分业务数据

    Args:
        text: 财报文本内容

    Returns:
        包含分业务数据的字典
    """
    segments = []

    # 查找分业务收入表格
    # 简化版本：查找包含"分部"或"业务"的表格内容
    segment_pattern = r'([^\n\r]{2,20})\s*([0-9,]+(?:\.[0-9]+)?)\s*([0-9.]+)%'

    matches = re.finditer(segment_pattern, text)
    for match in matches:
        segment_name = match.group(1)
        segment_revenue = match.group(2).replace(',', '')
        segment_ratio = match.group(3)

        # 过滤掉非业务行
        if not any(keyword in segment_name for keyword in ['合计', '总计', '小计', '公司', '分部']):
            segments.append({
                "segment_name": segment_name,
                "revenue": segment_revenue,
                "ratio": segment_ratio
            })

    return {"segments": segments}


def extract_shareholders(text: str) -> list:
    """
    从文本中提取股东信息

    Args:
        text: 财报文本内容

    Returns:
        股东信息列表
    """
    shareholders = []

    # 简化版本：查找股东表格
    # 实际实现需要更复杂的表格解析逻辑
    shareholder_pattern = r'([^\n\r]{2,20})\s*([0-9,]+)\s*([0-9.]+)%'

    matches = re.finditer(shareholder_pattern, text)
    for match in matches:
        name = match.group(1)
        shares = match.group(2).replace(',', '')
        ratio = match.group(3)

        # 过滤掉非股东行
        if not any(keyword in name for keyword in ['合计', '总计', '小计', '股东']):
            shareholders.append({
                "name": name,
                "shares": shares,
                "ratio": ratio
            })

        # 限制为前10大股东
        if len(shareholders) >= 10:
            break

    return shareholders


def extract_shareholders_from_sheet(sheet):
    """
    从Excel工作表中提取股东信息

    Args:
        sheet: openpyxl工作表对象

    Returns:
        股东信息列表
    """
    shareholders = []

    # 简化实现：假设股东信息在表格的前10行
    for i, row in enumerate(sheet.iter_rows(values_only=True, min_row=2)):
        if i >= 10:  # 只取前10大股东
            break

        if len(row) >= 3:
            name = str(row[0]) if row[0] else ""
            shares = str(row[1]) if row[1] else ""
            ratio = str(row[2]) if row[2] else ""

            # 过滤无效数据
            if name and shares and "%" in ratio:
                shareholders.append({
                    "name": name,
                    "shares": shares.replace(',', ''),
                    "ratio": ratio.replace('%', '')
                })

    return shareholders


def extract_rd_data(text: str) -> Dict[str, Any]:
    """
    从文本中提取研发投入数据

    Args:
        text: 财报文本内容

    Returns:
        包含研发数据的字典
    """
    rd_data = {}

    # 研发费用
    rd_expense_pattern = r'(?:研发费用|研发支出)[:：]\s*([0-9,]+(?:\.[0-9]+)?)\s*(?:元|万元|亿元)'
    rd_expense_match = re.search(rd_expense_pattern, text)
    if rd_expense_match:
        rd_data["rd_expense"] = rd_expense_match.group(1).replace(',', '')

    # 研发费用率
    rd_ratio_pattern = r'(?:研发费用率|研发投入占收入比例)[:：]\s*([0-9.]+)%'
    rd_ratio_match = re.search(rd_ratio_pattern, text)
    if rd_ratio_match:
        rd_data["rd_ratio"] = rd_ratio_match.group(1)

    return rd_data


def main():
    """主函数"""
    parser = argparse.ArgumentParser(description='解析财报文件')
    parser.add_argument('--input', required=True, help='财报文件路径')
    parser.add_argument('--output', required=True, help='输出JSON文件路径')

    args = parser.parse_args()

    # 检查输入文件
    input_path = Path(args.input)
    if not input_path.exists():
        print(f"错误: 文件不存在 - {args.input}")
        sys.exit(1)

    # 根据文件扩展名选择解析方法
    file_ext = input_path.suffix.lower()

    try:
        if file_ext == '.pdf':
            data = parse_pdf(str(input_path))
        elif file_ext in ['.xlsx', '.xls']:
            data = parse_excel(str(input_path))
        elif file_ext in ['.html', '.htm']:
            data = parse_html(str(input_path))
        elif file_ext == '.csv':
            data = parse_csv(str(input_path))
        else:
            print(f"错误: 不支持的文件格式 - {file_ext}")
            sys.exit(1)

        # 保存结果
        with open(args.output, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        print(f"✓ 财报解析完成")
        print(f"✓ 基本信息字段数: {len(data.get('basic_info', {}))}")
        print(f"✓ 财务指标数: {len(data.get('financial_data', {}))}")
        print(f"✓ 分业务数: {len(data.get('segment_data', {}).get('segments', []))}")
        print(f"✓ 股东信息数: {len(data.get('shareholder_data', []))}")
        print(f"✓ 输出文件: {args.output}")

    except Exception as e:
        print(f"错误: 解析失败 - {str(e)}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()
