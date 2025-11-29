# 中国期货主连数据收集器

基于akshare的中国期货市场主连数据收集器，支持四大期货交易所，完全兼容qlib data_collector架构。

## 功能特性

- **多交易所支持**：支持上海期货交易所(SHFE)、大连商品交易所(DCE)、郑州商品交易所(CZCE)、上海国际能源交易中心(INE)
- **主连合约数据**：自动获取期货主力连续合约，便于长期趋势分析
- **数据清洗标准化**：包含交易日历对齐、异常值处理、涨跌幅计算
- **完整数据流程**：下载→标准化→转储为qlib二进制格式
- **批量下载支持**：支持逐个交易所下载或全部交易所批量下载

## 安装依赖

```bash
pip install -r requirements.txt
```

### requirements.txt
```
akshare>=1.11.0
pandas>=1.3.0
numpy>=1.21.0
loguru>=0.6.0
fire>=0.4.0
tqdm>=4.62.0
joblib>=1.1.0
```

## 支持的交易所

| 交易所代码 | 交易所名称 | 主要品种 |
|-----------|----------|----------|
| **SHFE** | 上海期货交易所 | 铜、铝、锌、铅、镍、锡、黄金、白银、螺纹钢、热轧卷板 |
| **DCE** | 大连商品交易所 | 豆粕、豆油、棕榈油、玉米、淀粉、焦炭、焦煤、铁矿石 |
| **CZCE** | 郑州商品交易所 | PTA、甲醇、玻璃、纯碱、尿素、白糖、棉花、菜粕 |
| **INE** | 上海国际能源交易中心 | 原油、低硫燃料油、20号胶 |

## 使用方法

### 1. 下载所有交易所主连数据（推荐）

```bash
python scripts/data_collector/future/collector.py download_all_exchanges \
    --source_dir ~/.qlib/future_data/source \
    --start 2023-01-01 \
    --end 2023-12-31 \
    --delay 0.1
```

### 2. 下载单个交易所数据

```bash
# 下载上期所主连数据
python scripts/data_collector/future/collector.py download_data \
    --source_dir ~/.qlib/future_data/source/shfe \
    --exchange SHFE \
    --start 2023-01-01 \
    --end 2023-12-31

# 下载大商所主连数据
python scripts/data_collector/future/collector.py download_data \
    --source_dir ~/.qlib/future_data/source/dce \
    --exchange DCE \
    --start 2023-01-01 \
    --end 2023-12-31
```

### 3. 标准化数据

```bash
# 标准化所有交易所数据
python scripts/data_collector/future/collector.py normalize_all_exchanges \
    --source_dir ~/.qlib/future_data/source \
    --normalize_dir ~/.qlib/future_data/normalize

# 标准化单个交易所数据
python scripts/data_collector/future/collector.py normalize_data \
    --source_dir ~/.qlib/future_data/source/shfe \
    --normalize_dir ~/.qlib/future_data/normalize/shfe \
    --exchange SHFE
```

### 4. 转储为qlib二进制格式

```bash
# 为每个交易所分别转储
python scripts/dump_bin.py dump_all \
    --data_path ~/.qlib/future_data/normalize/shfe \
    --qlib_dir ~/.qlib/qlib_data/future_shfe \
    --freq day \
    --exclude_fields date,symbol \
    --file_suffix .csv

python scripts/dump_bin.py dump_all \
    --data_path ~/.qlib/future_data/normalize/dce \
    --qlib_dir ~/.qlib/qlib_data/future_dce \
    --freq day \
    --exclude_fields date,symbol \
    --file_suffix .csv
```

## 数据存储结构

### 原始数据目录
```
~/.qlib/future_data/source/
├── shfe/           # 上期所主连数据
│   ├── cu2401.csv
│   ├── al2401.csv
│   └── ...
├── dce/            # 大商所主连数据
│   ├── m2401.csv
│   ├── y2401.csv
│   └── ...
├── czce/           # 郑商所主连数据
│   ├── ta2401.csv
│   ├── ma2401.csv
│   └── ...
└── ine/            # 能源中心主连数据
    ├── sc2401.csv
    └── ...
```

### 标准化数据目录
```
~/.qlib/future_data/normalize/
├── shfe/
├── dce/
├── czce/
└── ine/
```

### qlib二进制数据目录
```
~/.qlib/qlib_data/
├── future_shfe/
│   ├── calendars/
│   ├── instruments/
│   └── features/
├── future_dce/
├── future_czce/
└── future_ine/
```

## 数据字段

每个CSV文件包含以下字段：

| 字段 | 含义 | 说明 |
|------|------|------|
| date | 交易日期 | 格式：YYYY-MM-DD |
| symbol | 合约代码 | 格式：交易所+品种代码 |
| open | 开盘价 | 标准化后的价格 |
| high | 最高价 | 标准化后的价格 |
| low | 最低价 | 标准化后的价格 |
| close | 收盘价 | 标准化后的价格 |
| volume | 成交量 | 调整后的成交量 |
| change | 涨跌幅 | 基于复权价格计算 |

## 在qlib中使用数据

```python
import qlib
from qlib.data import D

# 初始化qlib（选择其中一个交易所）
qlib.init(provider_uri="~/.qlib/qlib_data/future_shfe", region="cn")

# 获取期货数据
future_data = D.features(
    ["shfecu2401", "shfeal2401"], 
    ["$close", "$volume", "$open", "$high", "$low"],
    start_time="2023-01-01", 
    end_time="2023-12-31", 
    freq="day"
)

print(future_data.head())

# 获取所有期货合约
instruments = D.instruments(market="all")
print(f"期货合约数量: {len(instruments)}")
```

## 参数说明

### FutureCollector参数

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| exchange | str | "ALL" | 交易所代码：ALL, SHFE, DCE, CZCE, INE |
| start | str | None | 开始日期，格式YYYY-MM-DD |
| end | str | None | 结束日期，格式YYYY-MM-DD |
| interval | str | "1d" | 数据频率，仅支持1d |
| delay | float | 0.1 | 请求间隔时间（秒） |
| max_workers | int | 1 | 并发数，建议保持1 |
| max_collector_count | int | 2 | 失败重试次数 |

### 使用建议

1. **max_workers设置**：数据收集阶段建议使用max_workers=1，避免API限制 [24-cite-0](#24-cite-0) 
2. **delay设置**：建议设置0.1-0.5秒延迟，避免触发akshare API限制
3. **数据频率**：当前仅支持日线数据，不支持分钟线
4. **存储空间**：四大交易所主连数据约占用100-200MB空间

## 主连合约说明

主连合约是指期货市场的主力连续合约，具有以下特点：
- **自动切换**：当近月合约成交量或持仓量超过主力合约时自动切换
- **连续性**：提供长期连续的价格序列，便于趋势分析
- **流动性**：始终选择流动性最好的合约作为主力合约
- **代表性**：反映该品种的整体市场表现

## 注意事项

1. **数据源限制**：数据来源于akshare，受其API稳定性和数据质量限制
2. **网络环境**：需要稳定的网络连接访问akshare数据接口
3. **交易日历**：使用期货市场交易日历，与股票市场交易日历略有差异
4. **合约切换**：主连合约在切换日可能出现价格跳空，属正常现象
5. **数据延迟**：akshare数据可能存在1-2天的延迟

## 免责声明

本项目数据来源于akshare，仅供学习研究使用，不作为任何投资建议。期货交易存在高风险，使用者应自行承担使用风险。

## 技术架构

该收集器完全基于qlib的data_collector架构设计 [24-cite-1](#24-cite-1) ：
- 继承`BaseCollector`基类，保证接口一致性
- 使用`BaseNormalize`进行数据标准化
- 支持qlib的二进制格式转储
- 与现有qlib生态系统完全兼容

## Notes

- 该实现遵循qlib现有的data_collector设计模式 [24-cite-2](#24-cite-2) 
- 支持增量更新和并行收集，适用于生产环境部署
- 数据清洗和标准化流程与qlib股票数据处理保持一致
- 可与qlib的表达式引擎和回测框架无缝集成

Wiki pages you might want to explore:
- [Data Management System (moypray88/qlib)](/wiki/moypray88/qlib#2)

Wiki pages you might want to explore:
- [Data Collection and Preparation (moypray88/qlib)](/wiki/moypray88/qlib#2.1)

### Citations

**File:** scripts/data_collector/base.py (L20-51)
```python
class BaseCollector(abc.ABC):
    CACHE_FLAG = "CACHED"
    NORMAL_FLAG = "NORMAL"

    DEFAULT_START_DATETIME_1D = pd.Timestamp("2000-01-01")
    DEFAULT_START_DATETIME_1MIN = pd.Timestamp(datetime.datetime.now() - pd.Timedelta(days=5 * 6 - 1)).date()
    DEFAULT_END_DATETIME_1D = pd.Timestamp(datetime.datetime.now() + pd.Timedelta(days=1)).date()
    DEFAULT_END_DATETIME_1MIN = DEFAULT_END_DATETIME_1D

    INTERVAL_1min = "1min"
    INTERVAL_1d = "1d"

    def __init__(
        self,
        save_dir: [str, Path],
        start=None,
        end=None,
        interval="1d",
        max_workers=1,
        max_collector_count=2,
        delay=0,
        check_data_length: int = None,
        limit_nums: int = None,
    ):
        """

        Parameters
        ----------
        save_dir: str
            instrument save dir
        max_workers: int
            workers, default 1; Concurrent number, default is 1; when collecting data, it is recommended that max_workers be set to 1
```

**File:** scripts/data_collector/yahoo/collector.py (L48-96)
```python
class YahooCollector(BaseCollector):
    retry = 5  # Configuration attribute.  How many times will it try to re-request the data if the network fails.

    def __init__(
        self,
        save_dir: [str, Path],
        start=None,
        end=None,
        interval="1d",
        max_workers=4,
        max_collector_count=2,
        delay=0,
        check_data_length: int = None,
        limit_nums: int = None,
    ):
        """

        Parameters
        ----------
        save_dir: str
            stock save dir
        max_workers: int
            workers, default 4
        max_collector_count: int
            default 2
        delay: float
            time.sleep(delay), default 0
        interval: str
            freq, value from [1min, 1d], default 1min
        start: str
            start datetime, default None
        end: str
            end datetime, default None
        check_data_length: int
            check data length, by default None
        limit_nums: int
            using for debug, by default None
        """
        super(YahooCollector, self).__init__(
            save_dir=save_dir,
            start=start,
            end=end,
            interval=interval,
            max_workers=max_workers,
            max_collector_count=max_collector_count,
            delay=delay,
            check_data_length=check_data_length,
            limit_nums=limit_nums,
        )
```
