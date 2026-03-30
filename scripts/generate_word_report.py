"""
私募投资报告生成器 - Word报告生成脚本

功能：根据财务数据和公司信息生成符合私募投资机构标准的Word报告

重要说明：
- 本脚本仅负责根据已有数据生成Word文档
- 不负责爬取或补充数据
- 如果数据缺失，会显示提示信息
- 智能体应该在调用本脚本之前，确保所有必需数据都已准备好
- 禁止在最终报告中出现占位符提示

报告结构：
1. 标题区：股票代码 + 公司名称
2. 公司基本情况
3. 公司股东情况
4. 主营业务
5. 公司要点
6. 公司客户
7. 竞争对比分析
8. 投资者关系问答
9. 估值分析
"""

import argparse
import json
import sys
import re
from pathlib import Path
from typing import Dict, Any, Optional, List
from datetime import datetime

# 导入docx相关模块
try:
    from docx import Document
    from docx.shared import Pt, RGBColor, Inches, Cm
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
    from docx.oxml.ns import qn
except ImportError:
    raise ImportError("需要安装python-docx: pip install python-docx")


def validate_json_file(file_path: str) -> bool:
    """
    验证JSON文件格式是否正确

    Args:
        file_path: JSON文件路径

    Returns:
        bool: True表示格式正确，False表示格式错误

    Raises:
        SystemExit: 当JSON格式错误时，程序退出并显示错误信息
    """
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            json.load(f)
        return True
    except json.JSONDecodeError as e:
        print(f"❌ JSON格式错误: {file_path}")
        print(f"   错误位置: 第{e.lineno}行，第{e.colno}列")
        print(f"   错误信息: {e.msg}")
        print(f"   错误内容: {e.doc[:max(0, e.pos)]}...{e.doc[e.pos:min(e.pos+50, len(e.doc))]}")
        print(f"\n❌ 请检查JSON文件格式，确保所有字符串中的双引号已正确转义（使用\\\"）")
        print(f"   示例错误: \"answer\": \"公司产品是\"EXPLORER NO.1\"和\"BYD CHANGZHOU\"\"")
        print(f"   正确格式: \"answer\": \"公司产品是\\\"EXPLORER NO.1\\\"和\\\"BYD CHANGZHOU\\\"\"")
        sys.exit(1)
    except Exception as e:
        print(f"❌ 读取JSON文件失败: {file_path}")
        print(f"   错误信息: {str(e)}")
        sys.exit(1)


def validate_financial_metrics_unit(financial_data: Dict[str, Any]) -> List[str]:
    """
    验证财务数据单位是否一致

    检查营收规模是否在合理范围内（科创板公司营收通常在1-500亿元）

    Args:
        financial_data: 财务数据字典

    Returns:
        警告消息列表
    """
    warnings = []

    metrics = financial_data.get('financial_data', {})
    revenue = metrics.get('revenue', {})

    if not revenue:
        warnings.append("⚠️  财务数据中缺少营业收入数据")
        return warnings

    for year, value in revenue.items():
        try:
            revenue_value = float(value)

            # 检查营收规模是否合理
            if revenue_value < 0.1:
                warnings.append(f"⚠️  {year}年营业收入为{value}亿元，数值过小，可能存在单位错误（是否应为亿元？）")
            elif revenue_value < 1:
                warnings.append(f"⚠️  {year}年营业收入为{value}亿元，可能存在单位错误（科创板公司营收通常在1-500亿元范围）")
            elif revenue_value > 100000:
                warnings.append(f"⚠️  {year}年营业收入为{value}亿元，数值异常大，请检查单位（是否应为亿元？）")

        except (ValueError, TypeError):
            continue

    return warnings


def validate_field_names(data: Dict[str, Any]) -> List[str]:
    """
    验证字段名是否符合规范

    Args:
        data: financial_data 字典

    Returns:
        错误列表，如果没有错误则返回空列表
    """
    errors = []

    # 必需的顶级字段
    required_fields = ['basic_info', 'financial_data', 'segment_data', 'shareholder_data']

    for field in required_fields:
        if field not in data:
            errors.append(f"❌ 缺少必需字段: '{field}'")

    # 检查是否使用了错误的字段名
    wrong_field_mappings = {
        'financial_metrics': '应该使用 financial_data',
        'business_breakdown': '应该使用 segment_data',
        'shareholder_info': '应该使用 shareholder_data',
    }

    for wrong_field, hint in wrong_field_mappings.items():
        if wrong_field in data:
            errors.append(f"❌ 发现错误的字段名: '{wrong_field}'，{hint}")

    # 检查 segment_data 结构
    if 'segment_data' in data:
        if not isinstance(data['segment_data'], dict):
            errors.append("❌ segment_data 应该是一个对象")
        elif 'segments' not in data['segment_data']:
            errors.append("❌ segment_data 缺少必需字段: segments")

    # 检查 shareholder_data 结构
    if 'shareholder_data' in data:
        if not isinstance(data['shareholder_data'], list):
            errors.append("❌ shareholder_data 应该是一个数组")
        elif len(data['shareholder_data']) > 0:
            # 检查第一个股东的字段
            first_shareholder = data['shareholder_data'][0]
            required_shareholder_fields = ['name', 'shares', 'ratio']
            for field in required_shareholder_fields:
                if field not in first_shareholder:
                    errors.append(f"❌ 股东数据缺少必需字段: {field}")

            # 检查是否使用了错误的股东字段名
            wrong_shareholder_mappings = {
                'shareholder_name': '应该使用 name',
                'shareholding_number': '应该使用 shares',
                'shareholding_ratio': '应该使用 ratio',
            }
            for wrong_field, hint in wrong_shareholder_mappings.items():
                if wrong_field in first_shareholder:
                    errors.append(f"❌ 股东数据中发现错误的字段名: '{wrong_field}'，{hint}")

    return errors


def validate_financial_metrics_financially(financial_data: Dict[str, Any]) -> List[str]:
    """
    验证财务指标的合理性

    检查项：
    - 毛利率：应在5%-80%之间
    - 净利率：应在0%-50%之间
    - 同比增长率：应不超过200%（除非特殊情况）

    Args:
        financial_data: 财务数据字典

    Returns:
        警告消息列表
    """
    warnings = []

    def parse_percentage(value: str) -> float:
        """解析百分比字符串"""
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            value = value.replace('%', '').strip()
            try:
                return float(value)
            except ValueError:
                return 0.0
        return 0.0

    metrics = financial_data.get('financial_data', {})

    # 毛利率校验
    gross_margin = metrics.get('gross_margin', {})
    for year, value in gross_margin.items():
        margin = parse_percentage(value)
        if margin < 0:
            warnings.append(f"⚠️  {year}年毛利率为{value}，异常低，请确认")
        elif margin > 80:
            warnings.append(f"⚠️  {year}年毛利率为{value}，异常高，请确认")

    # 净利率校验
    net_margin = metrics.get('net_margin', {})
    for year, value in net_margin.items():
        margin = parse_percentage(value)
        if margin < -20:
            warnings.append(f"⚠️  {year}年净利率为{value}，亏损严重，请确认")
        elif margin > 50:
            warnings.append(f"⚠️  {year}年净利率为{value}，异常高，请确认")

    # 营收增长率校验
    revenue_growth = metrics.get('revenue_growth', {})
    for year, value in revenue_growth.items():
        growth = parse_percentage(value)
        if growth > 200:
            warnings.append(f"⚠️  {year}年营收增长率为{value}，异常高，请确认是否为并购等特殊原因")
        elif growth < -80:
            warnings.append(f"⚠️  {year}年营收增长率为{value}，异常低，请确认是否为业务剥离等特殊原因")

    return warnings


def validate_report_content(doc_path: str) -> Dict[str, Any]:
    """
    验证生成的Word报告内容完整性

    检查项：
    - 是否存在占位符（[待补充]、[格式错误]等）
    - 所有章节是否有实际内容
    - 表格是否有数据

    Args:
        doc_path: Word文档路径

    Returns:
        验证结果字典，包含是否通过、问题列表、状态
    """
    try:
        from docx import Document
    except ImportError:
        return {
            'has_issues': False,
            'issues': ['无法验证报告内容：未安装python-docx'],
            'status': 'SKIP'
        }

    doc = Document(doc_path)
    issues = []

    # 检查占位符
    placeholder_patterns = [
        '[待补充]',
        '[格式错误]',
        '[此处由智能体',
        '[财务数据',
        '[股东信息',
        '[客户信息',
        '[竞争',
        '[风险',
        '[投资',
        '[占位'
    ]

    for para in doc.paragraphs:
        text = para.text
        if any(pattern in text for pattern in placeholder_patterns):
            issues.append(f"发现占位符: {text[:60]}...")

    # 检查章节内容
    chapter_titles = []
    current_chapter = None
    empty_chapters = []

    # 用 document.element.body 检查实际内容（包括表格）
    from docx.oxml.ns import qn
    body = doc.element.body

    for i, para in enumerate(doc.paragraphs):
        if para.style.name.startswith('Heading 2'):
            current_chapter = para.text
            chapter_titles.append(current_chapter)

            # 检查章节标题后到下一个标题之间是否有内容
            has_content = False
            for j in range(i + 1, len(doc.paragraphs)):
                next_para = doc.paragraphs[j]
                if next_para.style.name.startswith('Heading'):
                    break
                if next_para.text.strip():
                    has_content = True
                    break

            # 也检查是否有表格
            if not has_content:
                # 获取标题段落在 body 中的位置
                heading_elem = para._element
                for sibling in heading_elem.itersiblings():
                    tag = sibling.tag.split('}')[-1] if '}' in sibling.tag else sibling.tag
                    if tag == 'tbl':
                        has_content = True
                        break
                    if tag == 'p':
                        style = sibling.find(qn('w:pPr'))
                        if style is not None:
                            pStyle = style.find(qn('w:pStyle'))
                            if pStyle is not None and 'Heading' in (pStyle.get(qn('w:val'), '')):
                                break
                        # 检查段落是否有文字
                        texts = sibling.findall('.//' + qn('w:t'))
                        if any(t.text and t.text.strip() for t in texts):
                            has_content = True
                            break

            if not has_content:
                empty_chapters.append(current_chapter)

    if empty_chapters:
        for chapter in empty_chapters:
            issues.append(f"章节 '{chapter}' 后无内容")

    return {
        'has_issues': len(issues) > 0,
        'issues': issues,
        'status': 'PASS' if not issues else 'FAIL',
        'chapter_count': len(chapter_titles)
    }


def create_report_document(financial_data: Dict[str, Any],
                         company_info: Dict[str, Any],
                         analysis_content: Dict[str, Any],
                         output_path: str) -> None:
    """
    创建Word格式投资报告

    Args:
        financial_data: 财务数据字典
        company_info: 公司信息字典
        analysis_content: 智能体生成的分析内容字典
        output_path: 输出文件路径
    """
    # 创建文档
    doc = Document()

    # 设置文档样式
    setup_document_styles(doc)

    # 添加内容
    add_report_content(doc, financial_data, company_info, analysis_content)

    # 保存文档
    doc.save(output_path)


def setup_document_styles(doc: Document):
    """
    设置文档样式

    Args:
        doc: Document对象
    """
    from docx.oxml.ns import qn
    from docx.shared import Pt

    # 设置默认字体
    doc.styles['Normal'].font.name = '宋体'
    doc.styles['Normal']._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
    doc.styles['Normal'].font.size = Pt(10.5)

    # 设置段落格式
    paragraph_format = doc.styles['Normal'].paragraph_format
    paragraph_format.line_spacing = 1.5
    paragraph_format.space_before = Pt(6)
    paragraph_format.space_after = Pt(6)


def add_report_content(doc: Document, financial_data: Dict[str, Any], company_info: Dict[str, Any], analysis_content: Dict[str, Any]):
    """
    添加报告内容

    Args:
        doc: Document对象
        financial_data: 财务数据
        company_info: 公司信息
        analysis_content: 智能体生成的分析内容
    """
    basic_info = financial_data.get('basic_info', {})
    metrics = financial_data.get('financial_data', {})
    segments = financial_data.get('segment_data', {}).get('segments', [])
    shareholders = financial_data.get('shareholder_data', [])
    rd_data = financial_data.get('rd_data', {})

    stock_code = basic_info.get('stock_code', '')
    company_name = basic_info.get('company_name', '待补充')

    # 1. 标题
    title = doc.add_heading(f'{company_name}（{stock_code}）', level=1)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    doc.add_paragraph()  # 空行

    # 2. 公司基本情况
    doc.add_heading('一、公司基本情况', level=2)

    # 使用智能体生成的基本介绍
    basic_para = doc.add_paragraph()
    if analysis_content.get('basic_info_text'):
        basic_para.add_run(analysis_content['basic_info_text'])

    # 添加多年财务数据表格
    doc.add_paragraph()
    add_multi_year_financial_table(doc, metrics, segments, analysis_content.get('financial_note', ''), analysis_content.get('financial_summary', ''))

    doc.add_paragraph()

    # 3. 公司股东情况
    doc.add_heading('二、公司股东情况', level=2)

    # 添加前十大股东表格
    if shareholders:
        add_shareholders_table(doc, shareholders)
    else:
        doc.add_paragraph('股东信息待补充（请提供十大股东数据）')

    doc.add_paragraph()

    # 添加历史渊源故事
    if analysis_content.get('origin_story_text'):
        doc.add_paragraph(analysis_content['origin_story_text'])
    else:
        doc.add_paragraph('[此处由智能体根据公司历史、重要客户关系等信息生成]')

    doc.add_paragraph()

    # 4. 主营业务
    doc.add_heading('三、主营业务', level=2)

    if analysis_content.get('main_business_text'):
        doc.add_paragraph(analysis_content['main_business_text'])
    else:
        main_business = basic_info.get('main_business', '')
        if main_business:
            doc.add_paragraph(f'公司主营业务：{main_business}')

        # 分业务板块
        if segments:
            doc.add_paragraph()
            doc.add_paragraph('公司业务主要分类如下：')
            for i, segment in enumerate(segments, 1):
                segment_para = doc.add_paragraph(f'{i}、{segment["segment_name"]}')
                segment_para.paragraph_format.left_indent = Inches(0.25)

    doc.add_paragraph()

    # 5. 公司要点
    doc.add_heading('四、公司要点', level=2)
    company_points = analysis_content.get('company_points', [])
    if company_points:
        for i, point in enumerate(company_points, 1):
            doc.add_paragraph(f'{i}、{point}')
    else:
        doc.add_paragraph('[此处由智能体根据财务数据、行业情况等生成3-5个核心投资要点]')

    doc.add_paragraph()

    # 6. 公司客户
    doc.add_heading('五、公司客户', level=2)

    if analysis_content.get('customers_text'):
        doc.add_paragraph(analysis_content['customers_text'])
    else:
        customers = company_info.get('customers', [])
        if customers:
            for customer in customers:
                doc.add_paragraph(f'• {customer}')
        else:
            doc.add_paragraph('[客户信息待补充，智能体可根据财报内容或搜索结果生成]')

    doc.add_paragraph()

    # 7. 竞争对比分析
    doc.add_heading('六、竞争对比分析', level=2)
    if analysis_content.get('competition_analysis'):
        competition_analysis_data = analysis_content['competition_analysis']
        competition_text = competition_analysis_data.get('analysis_text', '')
        add_competition_analysis_table(doc, competition_analysis_data, competition_text)
    else:
        doc.add_paragraph('[此处由智能体生成与主要竞争对手的对比分析表格]')

    doc.add_paragraph()

    # 8. 投资者关系问答
    doc.add_heading('八、投资者关系问答', level=2)
    investor_qa = analysis_content.get('investor_qa', [])
    if investor_qa:
        for qa in investor_qa:
            # 问题标题加粗
            question_para = doc.add_paragraph()
            question_run = question_para.add_run(f'{qa["question"]}')
            question_run.bold = True
            # 答案
            doc.add_paragraph(f'答：{qa["answer"]}')
            doc.add_paragraph()
    else:
        doc.add_paragraph('[此处由智能体生成典型的投资者问答内容]')

    doc.add_paragraph()

    # 9. 风险分析
    doc.add_heading('九、风险分析', level=2)
    risk_analysis = analysis_content.get('risk_analysis', {})
    if risk_analysis:
        # 添加风险项目表格
        risk_items = risk_analysis.get('risk_items', [])
        if risk_items:
            # 创建表格
            table = doc.add_table(rows=1, cols=5)
            table.style = 'Light Grid Accent 1'

            # 表头
            header_cells = table.rows[0].cells
            headers = ['风险类别', '风险描述', '影响程度', '发生概率', '应对措施']
            for i, header in enumerate(headers):
                header_cells[i].text = header
                # 设置表头样式
                paragraph = header_cells[i].paragraphs[0]
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                for run in paragraph.runs:
                    run.font.bold = True
                    run.font.size = Pt(10)

            # 填充数据
            for item in risk_items:
                row_cells = table.add_row().cells
                row_cells[0].text = item.get('category', '')
                row_cells[1].text = item.get('description', '')
                row_cells[2].text = item.get('impact', '')
                row_cells[3].text = item.get('likelihood', '')
                row_cells[4].text = item.get('mitigation', '')

            # 设置表格列宽
            widths = [Cm(3), Cm(6), Cm(2), Cm(2), Cm(6)]
            for row in table.rows:
                for i, cell in enumerate(row.cells):
                    cell.width = widths[i]

            doc.add_paragraph()

        # 添加综合评估
        summary = risk_analysis.get('summary', '')
        if summary:
            doc.add_paragraph('综合评估：')
            summary_para = doc.add_paragraph(summary)
            summary_para.paragraph_format.left_indent = Cm(0.5)
    else:
        doc.add_paragraph('[此处由智能体分析并列举主要风险，包括市场风险、技术风险、财务风险等]')

    doc.add_paragraph()

    # 10. 估值分析
    doc.add_heading('十、估值分析', level=2)

    # 添加估值分析
    add_valuation_analysis(doc, financial_data, basic_info)

    # 添加智能体生成的估值分析详细内容
    if analysis_content.get('valuation_analysis'):
        doc.add_paragraph()
        valuation_analysis = analysis_content['valuation_analysis']
        
        # PE历史水平分析
        if valuation_analysis.get('pe_history'):
            doc.add_paragraph(f"PE历史水平分析：{valuation_analysis['pe_history']}")
        
        # PB历史水平分析
        if valuation_analysis.get('pb_history'):
            doc.add_paragraph(f"PB历史水平分析：{valuation_analysis['pb_history']}")
        
        # 行业对比分析
        if valuation_analysis.get('industry_comparison'):
            doc.add_paragraph(f"行业对比分析：{valuation_analysis['industry_comparison']}")
        
        # 估值水平评估
        if valuation_analysis.get('assessment'):
            doc.add_paragraph(f"估值评估：{valuation_analysis['assessment']}")

    # 添加智能体生成的投资建议
    if analysis_content.get('ai_investment_advice'):
        doc.add_paragraph()
        doc.add_paragraph(analysis_content['ai_investment_advice'])
    else:
        doc.add_paragraph()
        doc.add_paragraph('[此处由智能体根据估值数据提供投资建议]')

    # 报告日期
    doc.add_paragraph()
    date_para = doc.add_paragraph()
    date_para.add_run(f'报告生成日期：{datetime.now().strftime("%Y年%m月%d日")}')
    date_para.alignment = WD_ALIGN_PARAGRAPH.RIGHT

    # 免责声明
    doc.add_paragraph()
    doc.add_paragraph('━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━')
    disclaimer_para = doc.add_paragraph()
    disclaimer_para.add_run('免责声明：')
    disclaimer_para.runs[-1].font.bold = True
    doc.add_paragraph('本报告基于公开财务数据和市场信息进行分析，仅供投资参考，不构成投资建议。投资者应根据自身风险承受能力独立做出投资决策。本报告所引用的数据和观点均来源于公开渠道，不保证其准确性、完整性和及时性。投资有风险，入市需谨慎。')

    date_para.runs[0].font.size = Pt(9)
    date_para.runs[0].font.color.rgb = RGBColor(128, 128, 128)


def add_multi_year_financial_table(doc: Document, metrics: Dict[str, Any], segments: List[Dict[str, Any]], financial_note: str, financial_summary: str = ''):
    """
    添加多年财务数据表格（按照麦格米特格式）

    Args:
        doc: Document对象
        metrics: 财务指标字典（多年数据）
        segments: 分业务数据列表
        financial_note: 财务数据说明文本
        financial_summary: 财务数据点评（200字以内）
    """
    if not metrics:
        doc.add_paragraph('[财务数据待补充]')
        return

    # 获取所有年份
    all_years = set()
    for key in ['revenue', 'revenue_growth', 'cost', 'gross_margin', 'gross_margin_growth',
                'net_profit', 'net_profit_growth', 'net_margin', 'net_margin_growth']:
        if key in metrics and isinstance(metrics[key], dict):
            all_years.update(metrics[key].keys())

    # 排序年份（历史年份在前，预测年份在后）
    def _sort_year_key(x):
        """排序键：支持纯数字年份（2018）和报告期格式（2025三季报）"""
        x_str = str(x)
        # 提取年份数字
        match = re.match(r'^(\d{4})', x_str)
        if match:
            year = int(match.group(1))
        else:
            year = 9999
        
        # 报告期类型优先级：年报 > 季报
        if '年报' in x_str:
            season_order = 0  # 年报排最前
        elif '三季报' in x_str:
            season_order = 1  # 三季报
        elif '中报' in x_str:
            season_order = 2  # 中报
        elif '一季报' in x_str:
            season_order = 3  # 一季报
        elif '快报' in x_str:
            season_order = 4  # 快报
        else:
            season_order = 0  # 纯数字当作年报
        
        # 预测年份标记
        if 'E' in x_str:
            return (year, 5, 1)
        return (year, season_order, 0)
    
    years_list = sorted(all_years, key=_sort_year_key)

    if not years_list:
        doc.add_paragraph('[财务数据格式错误]')
        return

    # ========== 公司整体数据表格 ==========
    # 添加表格标题
    doc.add_heading('1. 公司整体财务数据', level=3)
    
    # 表格结构：第一列=指标名称，后续列=各年份数据
    # 表头行：指标 | 年份1 | 年份2 | ...
    
    # 准备数据行
    company_rows = [
        {'指标': '营业收入（亿元）', 'data': metrics.get('revenue', {})},
        {'指标': '营业收入增长率', 'data': metrics.get('revenue_growth', {})},
        {'指标': '营业成本（亿元）', 'data': metrics.get('cost', {})},
        {'指标': '毛利率', 'data': metrics.get('gross_margin', {})},
        {'指标': '毛利率增长率', 'data': metrics.get('gross_margin_growth', {})},
        {'指标': '净利润（亿元）', 'data': metrics.get('net_profit', {})},
        {'指标': '净利润增长率', 'data': metrics.get('net_profit_growth', {})},
        {'指标': '净利率', 'data': metrics.get('net_margin', {})},
        {'指标': '净利率增长率', 'data': metrics.get('net_margin_growth', {})}
    ]

    # 创建公司整体表格（行数 = 数据行数 + 1，列数 = 年份数 + 1）
    company_table = doc.add_table(rows=len(company_rows) + 1, cols=len(years_list) + 1)
    company_table.style = 'Light Grid Accent 1'

    # 设置年份行（第一行）
    company_table.rows[0].cells[0].text = '指标'
    for i, year in enumerate(years_list):
        company_table.rows[0].cells[i + 1].text = year

    # 填充公司整体数据
    for i, row_data in enumerate(company_rows):
        company_table.rows[i + 1].cells[0].text = row_data['指标']
        data_dict = row_data['data']
        if isinstance(data_dict, dict):
            for j, year in enumerate(years_list):
                value = data_dict.get(year, '')
                # 对于增长率字段（行数据中包含"增长率"），空值显示"-"
                is_growth_row = '增长率' in row_data['指标']
                if is_growth_row and (value is None or value == '' or str(value).strip() == ''):
                    company_table.rows[i + 1].cells[j + 1].text = '-'
                else:
                    company_table.rows[i + 1].cells[j + 1].text = str(value)

    doc.add_paragraph()

    # ========== 分业务数据表格 ==========
    if segments:
        doc.add_heading('2. 各业务板块财务数据', level=3)
        
        segment_count = 0
        for segment in segments:
            segment_name = segment.get('segment_name', '未知业务')
            segment_count += 1
            
            # 添加业务名称作为小标题
            doc.add_heading(f'{segment_count}、{segment_name}', level=4)
            
            # 分业务数据行
            segment_rows = [
                {'指标': '营业收入（亿元）', 'data': segment.get('revenue', {})},
                {'指标': '收入比例', 'data': segment.get('ratio', {})},
                {'指标': '营业成本（亿元）', 'data': segment.get('cost', {})},
                {'指标': '毛利率', 'data': segment.get('gross_margin', {})},
                {'指标': '毛利率增长率', 'data': segment.get('gross_margin_growth', {})}
            ]

            # 获取该业务的所有年份
            segment_years = set()
            for row in segment_rows:
                if isinstance(row['data'], dict):
                    segment_years.update(row['data'].keys())

            segment_years_list = sorted(segment_years, key=_sort_year_key)

            if not segment_years_list:
                continue

            # 创建分业务表格
            segment_table = doc.add_table(rows=len(segment_rows) + 1, cols=len(segment_years_list) + 1)
            segment_table.style = 'Light Grid Accent 1'

            # 设置年份行（第一行）
            segment_table.rows[0].cells[0].text = '指标'
            for i, year in enumerate(segment_years_list):
                segment_table.rows[0].cells[i + 1].text = year

            # 填充分业务数据
            for i, row_data in enumerate(segment_rows):
                segment_table.rows[i + 1].cells[0].text = row_data['指标']
                data_dict = row_data['data']
                if isinstance(data_dict, dict):
                    for j, year in enumerate(segment_years_list):
                        value = data_dict.get(year, '')
                        # 对于增长率字段（行数据中包含"增长率"），空值显示"-"
                        is_growth_row = '增长率' in row_data['指标']
                        if is_growth_row and (value is None or value == '' or str(value).strip() == ''):
                            segment_table.rows[i + 1].cells[j + 1].text = '-'
                        else:
                            segment_table.rows[i + 1].cells[j + 1].text = str(value)

            doc.add_paragraph()

    # 添加财务数据说明
    if financial_note:
        note_para = doc.add_paragraph()
        note_para.add_run('注：')
        note_para.runs[-1].font.bold = True
        note_para.add_run(financial_note)

    # 添加财务数据点评
    if financial_summary:
        doc.add_paragraph()
        summary_para = doc.add_paragraph()
        summary_para.add_run('财务点评：')
        summary_para.runs[-1].font.bold = True
        summary_para.add_run(financial_summary)


def add_valuation_analysis(doc: Document, financial_data: Dict[str, Any], basic_info: Dict[str, Any]):
    """
    添加估值分析

    根据公司盈利情况和最新估值数据，生成简明的投资建议。

    Args:
        doc: Document对象
        financial_data: 财务数据
        basic_info: 公司基本信息
    """
    financial_metrics = financial_data.get('financial_data', {})
    basic_info_data = financial_data.get('basic_info', {})

    # 获取估值数据（如果提供）
    valuation_data = financial_data.get('valuation_data', {})

    # 获取最新一年的净利润（用于判断盈利情况）
    net_profit = financial_metrics.get('net_profit', {})
    revenue = financial_metrics.get('revenue', {})

    # 找到最新的年份
    latest_year = None
    for year in sorted(net_profit.keys(), reverse=True):
        if not year.endswith('E'):  # 跳过预测年份
            latest_year = year
            break

    if not latest_year:
        doc.add_paragraph('[估值分析：缺少历史财务数据]')
        return

    # 获取最新年度的净利润和收入
    latest_net_profit = net_profit.get(latest_year, 0)
    latest_revenue = revenue.get(latest_year, 0)

    # 解析数值
    try:
        net_profit_value = float(latest_net_profit)
        revenue_value = float(latest_revenue)
    except (ValueError, TypeError):
        doc.add_paragraph('[估值分析：财务数据格式错误]')
        return

    # 判断公司是否盈利
    is_profitable = net_profit_value > 0

    # 创建估值数据表格
    table = doc.add_table(rows=6, cols=2)
    table.style = 'Light Grid Accent 1'

    # 添加表头
    table.rows[0].cells[0].text = '估值指标'
    table.rows[0].cells[1].text = '数值'

    # 添加数据行
    table.rows[1].cells[0].text = '当前股价'
    table.rows[1].cells[1].text = valuation_data.get('current_price', 'N/A')

    table.rows[2].cells[0].text = '总市值（亿）'
    table.rows[2].cells[1].text = valuation_data.get('market_cap', 'N/A')

    table.rows[3].cells[0].text = '静态市盈率（PE）'
    table.rows[3].cells[1].text = valuation_data.get('pe_static', valuation_data.get('pe', 'N/A'))

    table.rows[4].cells[0].text = '市净率（PB）'
    table.rows[4].cells[1].text = valuation_data.get('pb', 'N/A')

    table.rows[5].cells[0].text = '最近年度净利润'
    table.rows[5].cells[1].text = f"{net_profit_value:.2f}亿"

    # 添加估值评估段落
    doc.add_paragraph()
    pe_value = valuation_data.get('pe_static', valuation_data.get('pe', ''))
    pb_value = valuation_data.get('pb', '')
    market_cap = valuation_data.get('market_cap', '')

    if is_profitable:
        doc.add_paragraph(f"公司最近年度净利润为正（{net_profit_value:.2f}亿元），可使用市盈率（PE）估值。当前静态市盈率为{pe_value}倍，市净率为{pb_value}倍，总市值{market_cap}亿元。")
    else:
        doc.add_paragraph(f"公司最近年度净利润为负（{net_profit_value:.2f}亿元），市盈率（PE）估值不适用。当前市净率为{pb_value}倍，总市值{market_cap}亿元。")


def add_shareholders_table(doc: Document, shareholders: List[Dict[str, Any]]):
    """
    添加股东信息表格

    Args:
        doc: Document对象
        shareholders: 股东信息列表
    """
    # 创建表格
    table = doc.add_table(rows=len(shareholders) + 2, cols=4)
    table.style = 'Light Grid Accent 1'

    # 表头
    headers = ['序号', '股东名称', '持股数量(股)', '占总股本比例(%)']
    for i, header in enumerate(headers):
        cell = table.rows[0].cells[i]
        cell.text = header
        # 设置表头格式
        run = cell.paragraphs[0].runs[0]
        run.font.bold = True

    # 填充股东数据
    for i, shareholder in enumerate(shareholders[:10], 1):  # 只显示前10名
        row = table.rows[i]
        row.cells[0].text = str(i)
        row.cells[1].text = str(shareholder.get('name', ''))
        
        # 持股数量：处理数字格式，添加千分位分隔符
        shares = shareholder.get('shares', '')
        if isinstance(shares, (int, float)):
            # 如果是数字，转换为带千分位的字符串
            row.cells[2].text = f"{shares:,.0f}"
        else:
            row.cells[2].text = str(shares)
        
        # 占股比例：处理数字和百分比格式
        ratio = shareholder.get('ratio', '')
        if isinstance(ratio, (int, float)):
            # 如果是数字（如0.85），转换为百分比格式
            row.cells[3].text = f"{ratio * 100:.2f}%" if ratio < 1 else f"{ratio:.2f}%"
        elif isinstance(ratio, str) and ratio.replace('.', '').replace('-', '').isdigit():
            # 如果是数字字符串（如"85"或"0.85"），转换为百分比格式
            try:
                ratio_float = float(ratio)
                row.cells[3].text = f"{ratio_float * 100:.2f}%" if ratio_float < 1 else f"{ratio_float:.2f}%"
            except:
                row.cells[3].text = str(ratio)
        else:
            # 如果已经是百分比字符串（如"85.00%"），直接使用
            row.cells[3].text = str(ratio)

    # 计算合计值
    total_shares = 0
    total_ratio = 0.0

    for shareholder in shareholders[:10]:  # 只统计前10名
        # 累加持股数量
        shares = shareholder.get('shares', '')
        if isinstance(shares, (int, float)):
            total_shares += shares
        elif isinstance(shares, str):
            # 尝试解析字符串（处理"万股"格式）
            try:
                shares_str = shares.replace(',', '').replace('，', '').replace('万股', '')
                shares_float = float(shares_str)
                # 如果原字符串包含"万股"，需要转换为股
                if '万股' in shares:
                    shares_float *= 10000
                total_shares += shares_float
            except:
                pass

        # 累加持股比例
        ratio = shareholder.get('ratio', '')
        if isinstance(ratio, (int, float)):
            # 如果是数字，判断是否是百分比（<1表示小数形式，>=1表示百分比形式）
            if ratio < 1:
                total_ratio += ratio * 100  # 小数形式转为百分比
            else:
                total_ratio += ratio
        elif isinstance(ratio, str):
            # 尝试解析字符串（移除百分号）
            try:
                ratio_str = ratio.replace('%', '').strip()
                ratio_float = float(ratio_str)
                total_ratio += ratio_float
            except:
                pass

    # 合计行
    last_row = table.rows[len(shareholders) + 1]
    last_row.cells[0].text = ''
    last_row.cells[1].text = '合 计'
    # 转换为万股显示
    if total_shares >= 10000:
        last_row.cells[2].text = f"{total_shares/10000:,.2f}万股"
    else:
        last_row.cells[2].text = f"{total_shares:,.0f}" if total_shares > 0 else ''
    last_row.cells[3].text = f"{total_ratio:.2f}%" if total_ratio > 0 else ''

    # 添加报告期备注
    doc.add_paragraph()
    note_para = doc.add_paragraph()
    note_para.add_run('注：')
    note_para.runs[-1].font.bold = True
    note_para.add_run('前十大股东持股情况基于最近可获得的公开数据，数据来源包括公司年报、半年报或季度报告。股东持股比例可能因股份增减、转让等原因发生变化，实际情况请以公司最新公告为准。')


def add_competition_analysis_table(doc: Document, competition_data: Dict[str, Any], competition_text: str):
    """
    添加竞争对比分析表格

    Args:
        doc: Document对象
        competition_data: 竞争分析数据
        competition_text: 竞争分析文本（200-300字）
    """
    dimensions = competition_data.get('dimensions', [])
    competitors = competition_data.get('competitors', [])

    if not dimensions or not competitors:
        doc.add_paragraph('[竞争对比数据不完整]')
        return

    # 创建表格：行数 = 维度数 + 1（表头），列数 = 竞争对手数 + 1（维度列）
    table = doc.add_table(rows=len(dimensions) + 1, cols=len(competitors) + 1)
    table.style = 'Light Grid Accent 1'

    # 表头：第一列为"对比维度"，后续列为竞争对手名称
    table.rows[0].cells[0].text = '对比维度'
    for i, competitor in enumerate(competitors):
        table.rows[0].cells[i + 1].text = competitor.get('name', '')

    # 填充数据
    for i, dimension in enumerate(dimensions, 1):
        table.rows[i].cells[0].text = dimension
        for j, competitor in enumerate(competitors):
            metrics = competitor.get('metrics', {})
            table.rows[i].cells[j + 1].text = metrics.get(dimension, '')

    # 添加竞争分析文本
    if competition_text:
        doc.add_paragraph()
        doc.add_paragraph(competition_text)


def main():
    """主函数"""
    parser = argparse.ArgumentParser(description='生成Word投资报告')
    parser.add_argument('--financial_data', required=True, help='财务数据JSON文件路径')
    parser.add_argument('--company_info', help='公司信息JSON文件路径')
    parser.add_argument('--analysis_content', help='智能体生成的分析内容JSON文件路径')
    parser.add_argument('--output', required=True, help='输出Word文件路径')
    parser.add_argument('--debug', action='store_true', help='启用调试模式，输出详细信息')

    args = parser.parse_args()

    # 验证JSON文件格式
    print("正在验证JSON文件格式...")
    validate_json_file(args.financial_data)
    
    if args.company_info:
        validate_json_file(args.company_info)
    
    if args.analysis_content:
        validate_json_file(args.analysis_content)
    
    print("✓ JSON文件格式验证通过")

    # 读取财务数据
    try:
        with open(args.financial_data, 'r', encoding='utf-8') as f:
            financial_data = json.load(f)
        print(f"✓ 已加载财务数据")
        
        if args.debug:
            print("\n=== 调试信息：财务数据字段 ===")
            for key in ['basic_info', 'financial_data', 'shareholder_data', 'segment_data']:
                status = "✓" if key in financial_data else "✗"
                print(f"  {status} {key}: {'已加载' if key in financial_data else '缺失'}")
    except Exception as e:
        print(f"错误: 读取财务数据失败 - {str(e)}")
        sys.exit(1)

    # 字段名验证
    print("\n正在验证字段名...")
    field_errors = validate_field_names(financial_data)
    if field_errors:
        print("❌ 字段名验证失败：")
        for error in field_errors:
            print(f"  {error}")
        print("\n❌ 请检查 financial_data.json 文件的字段名是否符合规范")
        print("   正确的字段名：basic_info, financial_data, segment_data, shareholder_data")
        print("   详细规范请参考：references/data-format-spec.md")
        sys.exit(1)
    else:
        print("✓ 字段名验证通过")

    # 财务数据合理性校验
    print("\n正在验证财务数据合理性...")
    unit_warnings = validate_financial_metrics_unit(financial_data)
    financial_warnings = validate_financial_metrics_financially(financial_data)

    all_warnings = unit_warnings + financial_warnings

    if all_warnings:
        print("⚠️  数据验证警告：")
        for warning in all_warnings:
            print(f"  {warning}")
        print("\n提示：如果数据确实存在异常，请检查财报数据或数据解析结果")
    else:
        print("✓ 财务数据验证通过")

    # 读取公司信息（可选）
    company_info = {}
    if args.company_info:
        try:
            with open(args.company_info, 'r', encoding='utf-8') as f:
                company_info = json.load(f)
            print(f"✓ 已加载公司信息")
        except Exception as e:
            print(f"警告: 读取公司信息失败 - {str(e)}")
            print("将使用空的公司信息")

    # 读取智能体生成的分析内容（可选）
    analysis_content = {}
    if args.analysis_content:
        try:
            with open(args.analysis_content, 'r', encoding='utf-8') as f:
                analysis_content = json.load(f)
            print(f"✓ 已加载智能体生成的分析内容")
            
            if args.debug:
                print("\n=== 调试信息：analysis_content 字段 ===")
                required_fields = [
                    'basic_info_text', 'financial_note', 'origin_story_text',
                    'main_business_text', 'company_points', 'customers_text',
                    'competition_analysis', 'investor_qa', 'risk_analysis',
                    'ai_investment_advice'
                ]
                for field in required_fields:
                    has_value = field in analysis_content and analysis_content[field]
                    status = "✓" if has_value else "✗"
                    value_info = f"{type(analysis_content[field]).__name__}" if has_value else "缺失"
                    if has_value and isinstance(analysis_content[field], list):
                        value_info = f"数组({len(analysis_content[field])}项)"
                    elif has_value and isinstance(analysis_content[field], dict):
                        value_info = f"对象({len(analysis_content[field])}键)"
                    print(f"  {status} {field}: {value_info}")
        except Exception as e:
            print(f"错误: 读取分析内容失败 - {str(e)}")
            print(f"   请检查 {args.analysis_content} 文件的JSON格式是否正确")
            print(f"   常见错误：字符串中的双引号未转义，应使用 \\\" 而不是 \"")
            sys.exit(1)

    # 生成报告
    try:
        create_report_document(financial_data, company_info, analysis_content, args.output)

        print(f"✓ 投资报告生成完成")
        print(f"✓ 输出文件: {args.output}")

        # 验证生成的文档是否包含内容
        if Path(args.output).exists():
            doc_size = Path(args.output).stat().st_size
            if doc_size < 10240:  # 小于10KB可能有问题
                print(f"⚠️  警告: 生成的文档大小较小 ({doc_size} 字节)，可能内容不完整")

            # 统计段落数量
            try:
                from docx import Document
                verify_doc = Document(args.output)
                para_count = len(verify_doc.paragraphs)
                print(f"✓ 文档包含 {para_count} 个段落")

                if para_count < 10:
                    print(f"⚠️  警告: 文档段落数量较少，可能内容不完整")
            except Exception as e:
                print(f"⚠️  警告: 无法验证文档内容 - {str(e)}")

        # 验证报告内容完整性
        print("\n正在验证报告内容完整性...")
        validation = validate_report_content(args.output)

        if validation['has_issues']:
            print("⚠️  报告验证失败：")
            for issue in validation['issues'][:10]:  # 最多显示10个问题
                print(f"  - {issue}")
            if len(validation['issues']) > 10:
                print(f"  ... 还有 {len(validation['issues']) - 10} 个问题")
            print("\n建议：补充缺失的内容后重新生成")
        else:
            print("✓ 报告内容验证通过")
            if 'chapter_count' in validation:
                print(f"✓ 报告包含 {validation['chapter_count']} 个章节")

    except Exception as e:
        print(f"错误: 生成报告失败 - {str(e)}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()
