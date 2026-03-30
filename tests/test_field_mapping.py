"""
cn_to_en 字段映射单元测试
运行: python3 tests/test_field_mapping.py
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))

from fetch_company_data_jina import _cn_to_en, _normalize_period, _validate_financial_data


def test_cn_to_en():
    """测试中文字段名 → 英文字段名映射"""
    cases = [
        # 基础字段（精确匹配）
        ('营业收入', 'revenue'),
        ('营业总收入', 'revenue'),
        ('营业成本', 'cost'),
        ('净利润', 'net_profit'),
        ('销售毛利率', 'gross_margin'),
        ('销售净利率', 'net_margin'),
        
        # 增长率（精确匹配，应优先于基础字段）
        ('营业收入增长率', 'revenue_growth'),
        ('营业总收入同比增长率', 'revenue_growth'),
        ('单季度.营业总收入同比增长率', 'revenue_growth'),
        ('净利润增长率', 'net_profit_growth'),
        ('归属母公司股东的净利润同比增长率', 'net_profit_growth'),
        ('单季度.归属母公司股东的净利润同比增长率', 'net_profit_growth'),
        
        # 复合字段（特殊处理）
        ('净利润/营业总收入(销售净利率)', 'net_margin'),
        ('单季度.营业总收入', 'revenue'),
        ('归属于母公司股东的净利润', 'net_profit'),
        ('扣除非经常性损益后归属于母公司股东的净利润', 'net_profit'),
        ('单季度.扣除非经常损益后的净利润', 'net_profit'),
        ('单季度.扣除非经常损益后的净利润同比增长率', 'net_profit_growth'),
        
        # 未知字段
        ('未知指标', ''),
    ]
    
    passed = 0
    failed = 0
    for cn_name, expected in cases:
        result = _cn_to_en(cn_name)
        if result == expected:
            passed += 1
        else:
            failed += 1
            print(f"  ❌ \"{cn_name}\" -> got '{result}', expected '{expected}'")
    
    print(f"\n_cn_to_en: {passed} passed, {failed} failed")
    return failed == 0


def test_normalize_period():
    """测试报告期标准化"""
    cases = [
        ('2025三季报', ('2025', 3)),
        ('2025中报', ('2025', 2)),
        ('2025一季报', ('2025', 1)),
        ('2024年报', ('2024', 4)),
        ('2024', ('2024', 5)),
    ]
    
    passed = 0
    failed = 0
    for period, expected in cases:
        result = _normalize_period(period)
        if result == expected:
            passed += 1
        else:
            failed += 1
            print(f"  ❌ \"{period}\" -> got {result}, expected {expected}")
    
    print(f"\n_normalize_period: {passed} passed, {failed} failed")
    return failed == 0


def test_validate_financial_data():
    """测试财务数据校验"""
    # 正常数据
    good_data = {
        'revenue': {'2024': '5663', '2023': '4240'},
        'cost': {'2024': '4651', '2023': '3500'},
        'gross_margin': {'2024': '17.87%', '2023': '17.43%'},
        'net_profit': {'2024': '402.54', '2023': '300.41'},
    }
    warnings = _validate_financial_data(good_data)
    assert len(warnings) == 0, f"Good data should have no warnings, got: {warnings}"
    
    # 异常数据：revenue 里有百分比
    bad_data = {
        'revenue': {'2025': '5.543%'},
    }
    warnings = _validate_financial_data(bad_data)
    assert len(warnings) > 0, "Bad revenue data should produce warnings"
    
    print(f"\n_validate_financial_data: passed")
    return True


if __name__ == '__main__':
    print("=" * 50)
    print("字段映射单元测试")
    print("=" * 50)
    
    ok = True
    ok = test_cn_to_en() and ok
    ok = test_normalize_period() and ok
    ok = test_validate_financial_data() and ok
    
    print()
    if ok:
        print("✅ 全部通过")
    else:
        print("❌ 有测试失败")
        sys.exit(1)
