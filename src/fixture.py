"""离线样例数据：用于无网络时验证整条流水线（采集→标注→评分→热度→成刊）。"""
from __future__ import annotations

import datetime as dt

from .models import Item, make_item
from .util import UTC


def sample_items() -> list[Item]:
    now = dt.datetime.now(UTC)
    def hours_ago(h: int) -> dt.datetime:
        return now - dt.timedelta(hours=h)

    specs = [
        ("Nature Materials 报道无重稀土钕铁硼磁体矫顽力提升 38%",
         "研究团队通过晶界扩散与晶场调控，在 NdFeB 烧结磁体中将矫顽力提升 38%，并减少 Dy 添加量，给出完整对照与误差棒，数据开源。DOI: 10.1038/s41563-026-09999-x",
         "https://www.nature.com/articles/s41563-026-09999-x", "Nature Materials", "nature_mater", "overseas", "en", "paper", 1, 1.5, "10.1038/s41563-026-09999-x"),
        ("无重稀土钕铁硼磁体晶界扩散新策略：矫顽力提升 38%",
         "国内团队在 NdFeB 磁体晶界扩散方面取得进展，减少镝使用量并提升矫顽力，相关论文发表于 Nature Materials，待核查具体批次数据。",
         "https://news.sciencenet.cn/htmlnews/2026/12/999001.shtm", "科学网", "sciencenet", "domestic", "zh", "news", 3, 1.0, ""),
        ("工信部下达 2026 年第二批稀土开采与冶炼分离总量控制指标",
         "工信部、自然资源部下达 2026 年第二批稀土开采、冶炼分离总量控制指标，要求企业按月录入国家稀土产品追溯信息系统。",
         "https://www.miit.gov.cn/zwgk/zcwj/wjfb/tz/art/2026/art_001.html", "工业和信息化部", "miit", "domestic", "zh", "policy", 5, 1.6, ""),
        ("MIIT issues second batch of 2026 rare earth mining and separation quotas",
         "China's MIIT and MNR released the second batch of 2026 rare earth mining and separation quotas, with monthly traceability reporting.",
         "https://www.miit.gov.cn/english/001.html", "工业和信息化部英文", "miit_en", "overseas", "en", "policy", 8, 1.2, ""),
        ("中国稀土行业协会：12月24日稀土价格指数 254.4，氧化镝报价上行",
         "中国稀土行业协会发布今日稀土价格指数与主要稀土产品价格，氧化镝、氧化铽报价上行，市场成交活跃。",
         "https://ac-rei.org.cn/article/price-20261224", "中国稀土行业协会", "china_rare_earth_assoc", "domestic", "zh", "industry", 2, 1.6, ""),
        ("北方稀土发布关于稀土精矿交易价格的公告",
         "北方稀土公告披露与关联方稀土精矿交易价格调整及季度采购安排，具体条款以公告原文为准。",
         "http://static.cninfo.com.cn/finalpage/2026-12-24/001.html", "巨潮资讯网", "cninfo", "domestic", "zh", "industry", 6, 0.9, ""),
        ("CeO2 基无钒脱硝催化剂在 300℃ 实现 95% NOx 转化率",
         "铈基复合氧化物催化剂在宽温窗内表现出优异抗硫中毒能力，给出 100 小时稳定性测试与表征证据。",
         "https://pubs.acs.org/doi/10.1021/jacs.6c99999", "JACS", "crossref", "overseas", "en", "paper", 12, 1.3, "10.1021/jacs.6c99999"),
        ("某公司签署稀土永磁产业园战略合作协议",
         "某公司宣布与地方政府签署稀土永磁产业园战略合作框架协议，计划分期建设，未披露投资金额与技术指标。",
         "https://example.com/news/framework-agreement", "某产业媒体", "sciencenet", "domestic", "zh", "news", 20, 0.9, ""),
    ]
    out = []
    for title, summary, link, source, sid, region, lang, cat, age_h, weight, doi in specs:
        out.append(make_item(
            title=title, summary=summary, link=link, source=source, source_id=sid,
            region=region, lang=lang, category=cat, published_at=hours_ago(age_h),
            weight=weight, doi=doi,
        ))
    return out
