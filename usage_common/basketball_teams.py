# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

"""Team display metadata keyed by the SportScore standings slugs."""

import re
from typing import TypedDict
from zlib import crc32


class Team(TypedDict):
    abbr: str
    color: str
    names: dict[str, str]


def _team(abbr: str, color: str, en: str, tw: str, cn: str, ja: str = "", ko: str = "") -> Team:
    return {
        "abbr": abbr,
        "color": f"#{color}",
        "names": {"en": en, "zh-TW": tw, "zh-CN": cn, "ja": ja or en, "ko": ko or en},
    }


NBA_TEAMS = {
    "atlanta-hawks": _team("ATL", "e03a3e", "Hawks", "老鷹", "老鹰", "ホークス", "호크스"),
    "boston-celtics": _team(
        "BOS", "007a33", "Celtics", "塞爾提克", "凯尔特人", "セルティックス", "셀틱스"
    ),
    "brooklyn-nets": _team("BKN", "ffffff", "Nets", "籃網", "篮网", "ネッツ", "네츠"),
    "charlotte-hornets": _team("CHA", "00788c", "Hornets", "黃蜂", "黄蜂", "ホーネッツ", "호네츠"),
    "chicago-bulls": _team("CHI", "ce1141", "Bulls", "公牛", "公牛", "ブルズ", "불스"),
    "cleveland-cavaliers": _team(
        "CLE", "860038", "Cavaliers", "騎士", "骑士", "キャバリアーズ", "캐벌리어스"
    ),
    "dallas-mavericks": _team(
        "DAL", "00538c", "Mavericks", "獨行俠", "独行侠", "マーベリックス", "매버릭스"
    ),
    "denver-nuggets": _team("DEN", "fec524", "Nuggets", "金塊", "掘金", "ナゲッツ", "너기츠"),
    "detroit-pistons": _team("DET", "c8102e", "Pistons", "活塞", "活塞", "ピストンズ", "피스턴스"),
    "golden-state-warriors": _team(
        "GSW", "1d428a", "Warriors", "勇士", "勇士", "ウォリアーズ", "워리어스"
    ),
    "houston-rockets": _team("HOU", "ce1141", "Rockets", "火箭", "火箭", "ロケッツ", "로키츠"),
    "indiana-pacers": _team("IND", "fdbb30", "Pacers", "溜馬", "步行者", "ペイサーズ", "페이서스"),
    "los-angeles-clippers": _team(
        "LAC", "c8102e", "Clippers", "快艇", "快船", "クリッパーズ", "클리퍼스"
    ),
    "los-angeles-lakers": _team(
        "LAL", "552583", "Lakers", "湖人", "湖人", "レイカーズ", "레이커스"
    ),
    "memphis-grizzlies": _team(
        "MEM", "5d76a9", "Grizzlies", "灰熊", "灰熊", "グリズリーズ", "그리즐리스"
    ),
    "miami-heat": _team("MIA", "98002e", "Heat", "熱火", "热火", "ヒート", "히트"),
    "milwaukee-bucks": _team("MIL", "00471b", "Bucks", "公鹿", "雄鹿", "バックス", "벅스"),
    "minnesota-timberwolves": _team(
        "MIN", "236192", "Timberwolves", "灰狼", "森林狼", "ティンバーウルブズ", "팀버울브스"
    ),
    "new-orleans-pelicans": _team(
        "NOP", "c8102e", "Pelicans", "鵜鶘", "鹈鹕", "ペリカンズ", "펠리컨스"
    ),
    "new-york-knicks": _team("NYK", "006bb6", "Knicks", "尼克", "尼克斯", "ニックス", "닉스"),
    "oklahoma-city-thunder": _team("OKC", "007ac1", "Thunder", "雷霆", "雷霆", "サンダー", "선더"),
    "orlando-magic": _team("ORL", "0077c0", "Magic", "魔術", "魔术", "マジック", "매직"),
    "philadelphia-76ers": _team(
        "PHI", "006bb6", "76ers", "七六人", "76人", "セブンティシクサーズ", "세븐티식서스"
    ),
    "phoenix-suns": _team("PHX", "e56020", "Suns", "太陽", "太阳", "サンズ", "선즈"),
    "portland-trail-blazers": _team(
        "POR",
        "e03a3e",
        "Trail Blazers",
        "拓荒者",
        "开拓者",
        "トレイルブレイザーズ",
        "트레일블레이저스",
    ),
    "sacramento-kings": _team("SAC", "5a2d81", "Kings", "國王", "国王", "キングス", "킹스"),
    "san-antonio-spurs": _team("SAS", "c4ced4", "Spurs", "馬刺", "马刺", "スパーズ", "스퍼스"),
    "toronto-raptors": _team("TOR", "ce1141", "Raptors", "暴龍", "猛龙", "ラプターズ", "랩터스"),
    "utah-jazz": _team("UTA", "6c2ba8", "Jazz", "爵士", "爵士", "ジャズ", "재즈"),
    "washington-wizards": _team("WAS", "e31837", "Wizards", "巫師", "奇才", "ウィザーズ", "위저즈"),
}
CBA_TEAMS = {
    "beijing-shougang-ducks": _team(
        "BJD", "1769aa", "Beijing Ducks", "北京首鋼", "北京首钢", "北京ダックス", "베이징 덕스"
    ),
    "zhejiang-golden-bulls": _team(
        "ZGB", "c82938", "Zhejiang Golden Bulls", "浙江稠州", "浙江稠州", "浙江ブルズ", "저장 불스"
    ),
    "shanghai-jiushi-sharks": _team(
        "SHS", "e86822", "Shanghai Sharks", "上海大鯊魚", "上海大鲨鱼", "上海", "상하이"
    ),
    "zhejiang-guangsha-lions": _team(
        "ZGL", "e89b22", "Guangsha Lions", "浙江廣廈", "浙江广厦", "浙江ライオンズ", "저장 라이언스"
    ),
    "shanxi-loongs-fenjiu": _team(
        "SXL", "b62730", "Shanxi Loongs", "山西汾酒", "山西汾酒", "山西", "산시"
    ),
    "beijing-royal-fighters": _team(
        "BRF", "63398a", "Royal Fighters", "北控", "北控", "北京ロイヤル", "베이징 로열"
    ),
    "liaoning-flying-leopards": _team(
        "LFL", "167848", "Liaoning Leopards", "遼寧", "辽宁", "遼寧", "랴오닝"
    ),
    "shandong-hi-speed-kirin": _team(
        "SDK", "dca126", "Shandong Kirin", "山東高速", "山东高速", "山東", "산둥"
    ),
    "shenzhen-leopards": _team(
        "SZL", "c72e3d", "Shenzhen Leopards", "深圳", "深圳", "深圳", "선전"
    ),
    "qingdao-eagles": _team("QDE", "2374ad", "Qingdao Eagles", "青島", "青岛", "青島", "칭다오"),
    "guangzhou-loong-lions": _team(
        "GZL", "bd2934", "Guangzhou Loong Lions", "廣州龍獅", "广州龙狮", "広州", "광저우"
    ),
    "guangdong-southern-tigers": _team(
        "GDT", "df6c22", "Guangdong Tigers", "廣東宏遠", "广东宏远", "広東", "광둥"
    ),
    "fujian-xunxing-sturgeons": _team(
        "FJS", "245ca2", "Fujian Sturgeons", "福建潯興", "福建浔兴", "福建", "푸젠"
    ),
    "xinjiang-flying-tigers": _team(
        "XFT", "2365a8", "Xinjiang Tigers", "新疆廣匯", "新疆广汇", "新疆", "신장"
    ),
    "jilin-northeast-tigers": _team(
        "JLT", "e9a626", "Jilin Tigers", "吉林東北虎", "吉林东北虎", "吉林", "지린"
    ),
    "jiangsu-dragons-kentier": _team(
        "JSD", "2362a5", "Jiangsu Dragons", "江蘇肯帝亞", "江苏肯帝亚", "江蘇", "장쑤"
    ),
    "tianjin-pioneers": _team(
        "TJP", "24569a", "Tianjin Pioneers", "天津先行者", "天津先行者", "天津", "톈진"
    ),
    "nanjing-monkey-kings": _team(
        "NMK", "7e3a91", "Nanjing Monkey Kings", "南京同曦", "南京同曦", "南京", "난징"
    ),
    "ningbo-rockets": _team("NBR", "c82e39", "Ningbo Rockets", "寧波", "宁波", "寧波", "닝보"),
    "sichuan-jinqiang-blue-whales": _team(
        "SCW", "2168ac", "Sichuan Blue Whales", "四川金強", "四川金强", "四川", "쓰촨"
    ),
}
TEAMS = {**NBA_TEAMS, **CBA_TEAMS}
_SAFE_COLORS = ("#356ba3", "#a34462", "#20816f", "#9252a5", "#a95428", "#627432")


def team_display(slug: str, name: str, language: str) -> tuple[str, str, str]:
    team = TEAMS.get(slug)
    if team is not None:
        return team["names"].get(language, team["names"]["en"]), team["abbr"], team["color"]
    words = re.findall(r"[^\W_]+", name)
    initials = "".join(word[0] for word in words[:3])
    if len(words) == 1:
        initials = words[0][:3]
    color = _SAFE_COLORS[crc32(slug.encode("utf-8", errors="replace")) % len(_SAFE_COLORS)]
    return name, initials.upper() or "?", color
