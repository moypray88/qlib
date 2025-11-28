# Baostock Data Collector for Qlib

基于baostock的中国A股数据收集器，支持按交易所/板块分类下载股票数据。

## 功能特性

- **多市场支持**：支持上海主板(SH)、深圳主板(sz)、创业板(ChiNext)、科创板(STAR)、指数(INDEX)
- **自动分类**：根据股票代码前缀自动识别交易所归属 [17-cite-0](#17-cite-0) 
- **数据清洗**：包含复权因子计算、异常值处理、停牌处理等
- **避免重复下载**：通过参数控制避免全量数据与分市场数据重复 [17-cite-1](#17-cite-1) 

## 安装依赖

```bash
pip install baostock pandas loguru fire
```

## 使用方式

### 1. 下载所有市场数据（推荐）

```bash
python scripts/data_collector/baostock/collector.py download_all_markets \
    --source_dir ~/.qlib/baostock_data/source \
    --start 2020-01-01 \
    --end 2023-12-31 \
    --delay 0.1
```

### 2. 下载单个市场数据

```bash
# 下载科创板数据
python scripts/data_collector/baostock/collector.py download_data \
    --source_dir ~/.qlib/baostock_data/source/star \
    --exchange STAR \
    --start 2020-01-01 \
    --end 2023-12-31

# 下载创业板数据
python scripts/data_collector/baostock/collector.py download_data \
    --source_dir ~/.qlib/baostock_data/source/chinext \
    --exchange ChiNext \
    --start 2020-01-01 \
    --end 2023-12-31
```

### 3. 标准化数据

```bash
# 标准化所有市场数据
python scripts/data_collector/baostock/collector.py normalize_all_markets \
    --source_dir ~/.qlib/baostock_data/source \
    --normalize_dir ~/.qlib/baostock_data/normalize
```

### 4. 转储为qlib二进制格式

```bash
# 分别转储各市场数据
python scripts/dump_bin.py dump_all \
    --data_path ~/.qlib/baostock_data/normalize/sh \
    --qlib_dir ~/.qlib/qlib_data/baostock_sh \
    --freq day \
    --exclude_fields date,symbol \
    --file_suffix .csv

python scripts/dump_bin.py dump_all \
    --data_path ~/.qlib/baostock_data/normalize/sz \
    --qlib_dir ~/.qlib/qlib_data/baostock_sz \
    --freq day \
    --exclude_fields date,symbol \
    --file_suffix .csv
```

## 支持的市场

| 交易所代码 | 市场名称 | 股票代码规则                         | 说明 |
|-----------|----------|--------------------------------|------|
| SH | 上海主板 | 600xxx, 601xxx, 603xxx, 605xxx | 沪市主板股票 |
| sz | 深圳主板 | 000xxx                         | 深市主板股票 |
| ChiNext | 创业板 | 300xxx                         | 创业板股票 |
| STAR | 科创板 | 688xxx                         | 科创板股票 |
| INDEX | 指数 | sh.00 / sz.399                 | 各类指数 |
| ALL | 全部 | -                              | 所有A股股票 |

## 目录结构

下载后的数据目录结构：

```
~/.qlib/baostock_data/source/
├── sh/                    # 上海主板
│   ├── sh600000.csv
│   ├── sh600001.csv
│   └── ...
├── sz/                    # 深圳主板
│   ├── sz000001.csv
│   ├── sz000002.csv
│   └── ...
├── chinext/               # 创业板
│   ├── sz300001.csv
│   ├── sz300002.csv
│   └── ...
├── star/                  # 科创板
│   ├── sh688001.csv
│   ├── sh688002.csv
│   └── ...
└── index/                 # 指数
    ├── sh000001.csv
    ├── sh000300.csv
    └── ...
```

## 数据字段

每个CSV文件包含以下字段 [17-cite-2](#17-cite-2) ：

- `date`: 交易日期
- `symbol`: 股票代码
- `open`: 开盘价
- `high`: 最高价
- `low`: 最低价
- `close`: 收盘价
- `volume`: 成交量
- `amount`: 成交额
- `factor`: 复权因子
- `change`: 涨跌幅

## 在qlib中使用数据

```python
import qlib
from qlib.data import D

# 初始化qlib（选择其中一个市场）
qlib.init(provider_uri="~/.qlib/qlib_data/baostock_sh", region="cn")

# 获取上海主板股票
instruments = D.instruments(market="all")
print(f"上海主板股票数量: {len(instruments)}")

# 获取特定股票数据
df = D.features(
    ["sh600000", "sh600001"], 
    ["$close", "$volume", "Mean($close, 5)"],
    start_time="2020-01-01", 
    end_time="2023-12-31", 
    freq="day"
)

# 按市场筛选
from qlib.data.filter import NameDFilter

# 筛选科创板股票
star_filter = NameDFilter(name_rule_re='SH688.*')
star_instruments = D.instruments(market="all", filter_pipe=[star_filter])
```

## 参数说明

### BaostockCollectorCN1d参数

- `exchange`: 交易所/板块类型，支持SH、sz、ChiNext、STAR、INDEX、ALL
- `start`: 开始日期，默认None
- `end`: 结束日期，默认None
- `interval`: 数据频率，默认1d（仅支持日线）
- `delay`: 请求间隔，默认0秒
- `max_workers`: 并发数，默认4

### 注意事项

1. **无需region参数**：baostock收集器专门服务中国市场，无需指定region=cn [17-cite-3](#17-cite-3) 
2. **避免重复下载**：使用`download_all_markets`时默认跳过ALL市场，避免重复API调用 [17-cite-1](#17-cite-1) 
3. **数据标准化**：包含复权因子计算，首日收盘价标准化为1 [17-cite-4](#17-cite-4) 
4. **独立存储**：各市场数据独立存储，便于按需加载和分析

## 免责声明

本项目数据来源于baostock，仅供学习研究使用，不作为任何投资建议。使用者应自行承担使用风险。

## Notes

- 该收集器基于qlib的`BaseCollector`架构设计 [17-cite-5](#17-cite-5) 
- 遵循qlib数据收集器的标准化流程，与现有生态系统完全兼容
- 支持增量更新和并行收集，适用于生产环境部署

Wiki pages you might want to explore:
- [Data Management System (moypray88/qlib)](/wiki/moypray88/qlib#2)

### Citations
