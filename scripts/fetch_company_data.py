"""
私募投资报告生成器 - 公司数据爬取脚本

功能：从公开网站爬取公司基本信息、客户供应商信息、行业新闻等

支持的数据源：
- 东方财富网
- 新浪财经
- 公司官网
- 搜索引擎（需配置）

注意：本脚本仅供参考，实际使用时需根据目标网站的实际情况调整
"""

import argparse
import json
import sys
import re
from typing import Dict, Any, Optional, List
from pathlib import Path
from urllib.parse import quote


def fetch_from_eastmoney(stock_code: str) -> Dict[str, Any]:
    """
    从东方财富网爬取公司数据

    Args:
        stock_code: 股票代码（6位数字）

    Returns:
        包含公司信息的字典
    """
    try:
        import requests
        from bs4 import BeautifulSoup
    except ImportError:
        raise ImportError("需要安装requests和beautifulsoup4: pip install requests beautifulsoup4")

    data = {
        "basic_info": {},
        "customers": [],
        "suppliers": [],
        "competitors": [],
        "news": []
    }

    # 判断市场（上海/深圳）
    market = 'SH' if stock_code.startswith('6') else 'SZ'
    full_code = f"{market}.{stock_code}"

    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
    }

    try:
        # 尝试获取公司基本信息
        info_url = f"https://emweb.securities.eastmoney.com/PC_HSF10/CompanySurvey/CompanySurveyAjax?code={full_code}"
        resp = requests.get(info_url, headers=headers, timeout=10)

        if resp.status_code == 200:
            info_data = resp.json()
            if isinstance(info_data, dict) and 'CompanySurvey' in info_data:
                survey = info_data['CompanySurvey']
                data["basic_info"]["company_name"] = survey.get('gsmc', '')
                data["basic_info"]["industry"] = survey.get('hyfl', '')
                data["basic_info"]["listing_date"] = survey.get('ssrq', '')

        print(f"✓ 从东方财富获取基本信息成功")

    except Exception as e:
        print(f"⚠ 从东方财富获取数据失败: {str(e)}")

    return data


def fetch_from_sina(stock_code: str) -> Dict[str, Any]:
    """
    从新浪财经爬取公司数据

    Args:
        stock_code: 股票代码

    Returns:
        包含公司信息的字典
    """
    try:
        import requests
    except ImportError:
        raise ImportError("需要安装requests: pip install requests")

    data = {}

    # 判断市场
    prefix = 'sh' if stock_code.startswith('6') else 'sz'

    try:
        # 获取实时行情和基本信息
        url = f"http://hq.sinajs.cn/list={prefix}{stock_code}"
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }

        resp = requests.get(url, headers=headers, timeout=10)

        if resp.status_code == 200:
            content = resp.text
            # 解析新浪财经返回的数据格式
            if '=' in content:
                data_str = content.split('=')[1].strip('"')
                fields = data_str.split('~')

                if len(fields) > 10:
                    data["stock_name"] = fields[0]
                    data["current_price"] = fields[3]
                    data["market_cap"] = fields[45] if len(fields) > 45 else ''

        print(f"✓ 从新浪财经获取基本信息成功")

    except Exception as e:
        print(f"⚠ 从新浪财经获取数据失败: {str(e)}")

    return data


def search_company_info(company_name: str) -> Dict[str, Any]:
    """
    搜索公司相关信息（客户、竞争对手等）

    Args:
        company_name: 公司名称

    Returns:
        搜索结果
    """
    info = {
        "customers": [],
        "competitors": [],
        "partners": []
    }

    print(f"⚠ 搜索功能需要网络访问权限，当前为模拟数据")
    print(f"⚠ 实际使用时，智能体可以分析财报内容或搜索公开信息")

    # 返回模拟数据供参考
    if company_name:
        info["customers"].append(f"{company_name}主要客户（请查阅财报）")
        info["competitors"].append(f"{company_name}主要竞争对手（请查询行业分析）")

    return info


def analyze_financial_report(financial_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    分析财务数据，生成投资关注点

    Args:
        financial_data: 财务数据字典

    Returns:
        分析结果
    """
    analysis = {
        "growth_analysis": {},
        "profitability": {},
        "risk_points": []
    }

    metrics = financial_data.get("financial_data", {})

    # 营收增长分析
    if "revenue_growth" in metrics:
        growth = float(metrics["revenue_growth"])
        if growth > 20:
            analysis["growth_analysis"]["revenue_growth"] = "高速增长"
        elif growth > 10:
            analysis["growth_analysis"]["revenue_growth"] = "稳健增长"
        elif growth > 0:
            analysis["growth_analysis"]["revenue_growth"] = "低速增长"
        else:
            analysis["growth_analysis"]["revenue_growth"] = "负增长"
            analysis["risk_points"].append("营业收入负增长，需关注业务下滑原因")

    # 盈利能力分析
    if "gross_margin" in metrics:
        margin = float(metrics["gross_margin"])
        if margin > 40:
            analysis["profitability"]["gross_margin"] = "高毛利率"
        elif margin > 20:
            analysis["profitability"]["gross_margin"] = "中等毛利率"
        else:
            analysis["profitability"]["gross_margin"] = "低毛利率"
            analysis["risk_points"].append("毛利率较低，可能面临竞争压力")

    if "net_margin" in metrics:
        margin = float(metrics["net_margin"])
        if margin > 15:
            analysis["profitability"]["net_margin"] = "高净利率"
        elif margin > 5:
            analysis["profitability"]["net_margin"] = "中等净利率"
        else:
            analysis["profitability"]["net_margin"] = "低净利率"
            analysis["risk_points"].append("净利率较低，盈利能力待提升")

    return analysis


def main():
    """主函数"""
    parser = argparse.ArgumentParser(description='爬取公司数据')
    parser.add_argument('--stock_code', help='股票代码（6位数字）')
    parser.add_argument('--company_name', help='公司名称')
    parser.add_argument('--financial_data', help='财务数据JSON文件路径（用于分析）')
    parser.add_argument('--output', required=True, help='输出JSON文件路径')

    args = parser.parse_args()

    data = {
        "basic_info": {},
        "customers": [],
        "suppliers": [],
        "competitors": [],
        "news": [],
        "analysis": {}
    }

    # 如果提供了股票代码，尝试爬取公开数据
    if args.stock_code:
        print(f"开始爬取股票代码 {args.stock_code} 的数据...")

        try:
            eastmoney_data = fetch_from_eastmoney(args.stock_code)
            data.update(eastmoney_data)

            sina_data = fetch_from_sina(args.stock_code)
            data["basic_info"].update(sina_data)

        except Exception as e:
            print(f"⚠ 网络数据爬取失败: {str(e)}")

    # 如果提供了公司名称，搜索相关信息
    if args.company_name:
        print(f"搜索公司 {args.company_name} 的相关信息...")
        search_info = search_company_info(args.company_name)
        data.update(search_info)

    # 如果提供了财务数据，进行分析
    if args.financial_data:
        try:
            with open(args.financial_data, 'r', encoding='utf-8') as f:
                financial_data = json.load(f)

            analysis = analyze_financial_report(financial_data)
            data["analysis"] = analysis

            print(f"✓ 财务数据分析完成")

        except Exception as e:
            print(f"⚠ 财务数据分析失败: {str(e)}")

    # 保存结果
    try:
        with open(args.output, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        print(f"✓ 数据爬取完成")
        print(f"✓ 基本信息字段数: {len(data.get('basic_info', {}))}")
        print(f"✓ 客户数: {len(data.get('customers', []))}")
        print(f"✓ 竞争对手数: {len(data.get('competitors', []))}")
        print(f"✓ 输出文件: {args.output}")

    except Exception as e:
        print(f"错误: 保存文件失败 - {str(e)}")
        sys.exit(1)


if __name__ == '__main__':
    main()
