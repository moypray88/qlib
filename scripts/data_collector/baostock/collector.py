#!/usr/bin/env python
# -*- coding: utf-8 -*-
import sys
import fire
import baostock as bs
import pandas as pd
from typing import Iterable
from pathlib import Path
from loguru import logger

CUR_DIR = Path(__file__).resolve().parent
sys.path.append(str(CUR_DIR.parent.parent))

from data_collector.base import BaseCollector, Normalize, BaseNormalize, BaseRun


class BaostockCollectorCN1d(BaseCollector):
    def __init__(
            self,
            save_dir,
            start=None,
            end=None,
            interval="1d",
            max_workers=4,
            max_collector_count=2,
            delay=0,
            check_data_length=None,
            limit_nums=None,
            exchange="ALL",  # 交易所属性
    ):
        """
        Parameters
        ----------
        exchange : str
            交易所/板块类型，支持：
            - SH: 上海主板
            - sz: 深圳主板
            - ChiNext: 创业板
            - STAR: 科创板
            - INDEX: 指数
            - ALL: 全部A股（默认）
        """
        bs.login()
        self.exchange = exchange
        super().__init__(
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
    def _parse_inst_list(self, day):
        stock_list = []
        rs = bs.query_all_stock(day=day)

        while (rs.error_code == '0') & rs.next():
            row = rs.get_row_data()
            code = row[0]
            name = row[2]

            # 过滤ST股票
            if "ST" in name.upper():
                continue
            # 根据交易所/板块过滤
            if self._filter_by_exchange(code):
                stock_list.append(code)
        return stock_list

    def get_instrument_list(self):
        """根据交易所属性获取对应股票列表"""
        logger.info(f"Getting {self.exchange}  market stock symbols...")
        today = pd.Timestamp.now().strftime("%Y-%m-%d")
        stock_list = self._parse_inst_list(today)
        if len(stock_list) == 0:
            other_day = (pd.Timestamp.now() - pd.Timedelta(days=3)).strftime("%Y-%m-%d")
            stock_list = self._parse_inst_list(other_day)
        logger.info(f"Got {len(stock_list)} symbols for {self.exchange} market")
        return stock_list

    def _filter_by_exchange(self, code: str) -> bool:
        """根据交易所属性过滤股票代码"""
        if self.exchange == "SH":
            # 上海主板：600, 601, 603, 605开头
            return code.startswith("sh.60")
        elif self.exchange == "SZ":
            # 深圳主板：000开头
            return code.startswith("sz.00")
        elif self.exchange == "ChiNext":
            # 创业板：300开头
            return code.startswith("sz.30")
        elif self.exchange == "STAR":
            # 科创板：688开头
            return code.startswith("sh.68")
        elif self.exchange == "INDEX":
            # 指数：以1开头或包含指数标识
            return code.startswith(("sh.00", "sh.399"))
        elif self.exchange == "ALL":
            # 全部A股
            return True
        else:
            logger.warning(f"Unknown exchange: {self.exchange}, returning all stocks")
            return True

    def normalize_symbol(self, symbol):
        return symbol.replace(".", "").upper()

    def get_data(self, symbol, interval, start_datetime, end_datetime):
        """获取单个股票的日线数据"""
        self.sleep()

        rs = bs.query_history_k_data_plus(
            symbol,
            "date,code,open,high,low,close,volume,amount,adjustflag",
            start_date=start_datetime.strftime("%Y-%m-%d"),
            end_date=end_datetime.strftime("%Y-%m-%d"),
            frequency="d",
            adjustflag="3"  # 3表示不复权
        )

        data_list = []
        while (rs.error_code == '0') & rs.next():
            data_list.append(rs.get_row_data())

        if not data_list:
            return pd.DataFrame()

        df = pd.DataFrame(data_list, columns=rs.fields)
        df.columns = ["date", "symbol", "open", "high", "low", "close", "volume", "amount", "adjustflag"]
        df["symbol"] = df["symbol"].str.replace(".", "").str.upper()

        return df


class BaostockNormalizeCN1d(BaseNormalize):
    """Baostock日线数据标准化类"""

    def __init__(self, date_field_name="date", symbol_field_name="symbol", **kwargs):
        bs.login()
        super().__init__(date_field_name, symbol_field_name, **kwargs)

    def _get_calendar_list(self) -> Iterable[pd.Timestamp]:
        """获取交易日历"""
        rs = bs.query_trade_dates(
            start_date="2000-01-01",
            end_date=pd.Timestamp.now().strftime("%Y-%m-%d")
        )
        calendar_list = []
        while (rs.error_code == '0') & rs.next():
            row = rs.get_row_data()
            if row[1] == '1':  # is_trading_day
                calendar_list.append(pd.Timestamp(row[0]))
        return calendar_list

    def normalize(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        标准化数据并处理NaN值

        处理步骤:
        1. 日期格式转换
        2. 去重
        3. 日历对齐
        4. 处理NaN值
        5. 数据类型转换
        6. 计算复权因子
        """
        if df.empty:
            return df

        df = df.copy()

        # 步骤1: 转换日期格式
        df[self._date_field_name] = pd.to_datetime(df[self._date_field_name])
        df.set_index(self._date_field_name, inplace=True)

        # 步骤2: 去重(保留第一条记录)
        df = df[~df.index.duplicated(keep='first')]

        # 步骤3: 日历对齐 - 重新索引到交易日历
        if self._calendar_list:
            # 只对该股票的交易期间进行对齐
            stock_start = df.index.min()
            stock_end = df.index.max()

            # 创建该股票期间的交易日历
            calendar_df = pd.DataFrame(index=self._calendar_list)
            calendar_in_range = calendar_df.loc[stock_start:stock_end].index

            # 重新索引
            df = df.reindex(calendar_in_range)

            # 步骤4: 处理NaN值
        # 4.1 处理价格字段的NaN
        price_cols = ['open', 'high', 'low', 'close']
        for col in price_cols:
            if col in df.columns:
                # 价格字段使用前向填充
                df[col] = df[col].ffill()

                # 4.2 处理成交量的NaN
        if 'volume' in df.columns:
            # 成交量为0或NaN表示停牌
            df['volume'] = pd.to_numeric(df['volume'], errors='coerce')
            # 将NaN填充为0
            df['volume'] = df['volume'].fillna(0)

            # 标记停牌日(成交量为0或NaN)
            df['paused'] = 0
            df.loc[df['volume'] <= 0, 'paused'] = 1

            # 停牌日的价格使用前一交易日的收盘价
            mask_paused = df['paused'] == 1
            if mask_paused.any():
                for col in price_cols:
                    if col in df.columns:
                        df.loc[mask_paused, col] = df[col].ffill()

                        # 步骤5: 数据类型转换
        numeric_cols = ['open', 'high', 'low', 'close', 'volume']
        for col in numeric_cols:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors='coerce')

                # 步骤6: 计算复权因子
        # 使用第一个有效交易日的收盘价作为基准(标准化为1)
        if 'close' in df.columns:
            first_valid_close = df['close'].first_valid_index()
            if first_valid_close is not None:
                base_close = df.loc[first_valid_close, 'close']
                if base_close > 0:
                    df['factor'] = 1.0 / base_close

                    # 应用复权因子到价格
                    for col in price_cols:
                        if col in df.columns:
                            df[col] = df[col] * df['factor']

                            # 成交量除以复权因子
                    if 'volume' in df.columns:
                        df['volume'] = df['volume'] / df['factor']

                        # 步骤7: 计算日收益率
        if 'close' in df.columns:
            df['change'] = df['close'].pct_change()
            # 第一天的change设为0
            df.loc[df.index[0], 'change'] = 0

            # 步骤8: 最终的NaN处理
        # 对于仍然存在的NaN,使用0填充(主要是第一天的数据)
        df = df.fillna(0)

        # 步骤9: 恢复symbol列
        if self._symbol_field_name in df.columns:
            symbol = df.loc[df[self._symbol_field_name].first_valid_index(), self._symbol_field_name]
        else:
            # 如果没有symbol列,从文件名推断
            symbol = df.index.name if hasattr(df.index, 'name') else 'UNKNOWN'

        df[self._symbol_field_name] = symbol

        # 重置索引
        df.index.names = [self._date_field_name]
        df = df.reset_index()

        return df


class Run(BaseRun):
    def __init__(self, source_dir=None, normalize_dir=None, max_workers=1, interval="1d", region="CN"):
        super().__init__(source_dir, normalize_dir, max_workers, interval)
        self.region = region

    @property
    def collector_class_name(self):
        return f"BaostockCollector{self.region.upper()}{self.interval}"

    @property
    def normalize_class_name(self):
        return f"BaostockNormalize{self.region.upper()}{self.interval}"

    @property
    def default_base_dir(self):
        return CUR_DIR

    def download_all_markets(
            self,
            max_collector_count=2,
            delay=0,
            start=None,
            end=None,
            check_data_length=None,
            limit_nums=None,
            skip_all=True,  # 默认跳过ALL，避免重复下载
    ):
        """逐一下载各个交易所/板块的数据，避免重复下载"""

        if skip_all:
            logger.info("skip all markets to avoid duplicate download data.")

        # 更新后的交易所/板块列表
        markets = [
            ("SH", "上海主板"),
            ("SZ", "深圳主板"),
            ("ChiNext", "创业板"),
            ("STAR", "科创板"),
            ("INDEX", "指数")
        ]
        for market_code, market_name in markets:
            logger.info(f"begin to download {market_code} market data.")
            # 为每个市场创建独立的保存目录
            market_save_dir = self.source_dir / market_code.lower()
            market_save_dir.mkdir(parents=True, exist_ok=True)

            # 创建收集器实例
            collector = BaostockCollectorCN1d(
                save_dir=market_save_dir,
                start=start,
                end=end,
                interval=self.interval,
                max_workers=self.max_workers,
                max_collector_count=max_collector_count,
                delay=delay,
                check_data_length=check_data_length,
                limit_nums=limit_nums,
                exchange=market_code
            )

            # 下载数据
            collector.collector_data()
            logger.info(f"market {market_code} data is downloaded done.")

        logger.info("all the markets data download done.")

    def normalize_all_markets(
            self,
            date_field_name: str = "date",
            symbol_field_name: str = "symbol"
    ):
        """标准化各个交易所/板块的数据"""

        # 更新后的市场列表
        markets = ["sh", "sz", "chinext", "star", "index"]

        for market in markets:
            logger.info(f"begin to normalize market({market}) data.")
            # 源数据目录
            market_source_dir = self.source_dir / market
            if not market_source_dir.exists():
                logger.warning(f"{market} data source directory doesn't exist, ignore it.")
                continue

            # 标准化数据目录
            market_normalize_dir = self.normalize_dir / market
            market_normalize_dir.mkdir(parents=True, exist_ok=True)

            normalizer = Normalize(
                source_dir=market_source_dir,
                target_dir=market_normalize_dir,
                normalize_class=BaostockNormalizeCN1d,
                max_workers=self.max_workers,
                date_field_name=date_field_name,
                symbol_field_name=symbol_field_name
            )

            # 执行标准化
            normalizer.normalize()
        logger.info(f"market {market} normalize data done.")


if __name__ == "__main__":
    fire.Fire(Run)
