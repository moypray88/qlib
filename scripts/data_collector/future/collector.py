#!/usr/bin/env python
# -*- coding: utf-8 -*-

import abc
import copy
import sys
import fire
import time
import datetime
import numpy as np
import pandas as pd
import akshare as ak
from pathlib import Path
from typing import List, Union, Iterable
from concurrent.futures import ProcessPoolExecutor
from loguru import logger
from tqdm import tqdm
from joblib import Parallel, delayed

CUR_DIR = Path(__file__).resolve().parent
sys.path.append(str(CUR_DIR.parent.parent))

from data_collector.utils import get_calendar_list
from data_collector.base import BaseCollector, BaseNormalize, BaseRun, Normalize


class FutureCollector(BaseCollector):
    """期货数据收集器基类"""

    def __init__(
            self,
            save_dir: [str, Path],
            start=None,
            end=None,
            interval="1d",
            max_workers=1,
            max_collector_count=2,
            delay=2,
            check_data_length: int = None,
            limit_nums: int = None,
            exchange: str = "ALL"  # 交易所：ALL, SHFE, DCE, CZCE, INE
    ):
        """
        Parameters
        ----------
        exchange: str
            交易所代码，支持ALL(全部)、SHFE(上期所)、DCE(大商所)、CZCE(郑商所)、INE(能源中心)
        """
        # 必须在调用super().__init__()之前设置exchange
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
        self.init_datetime()

    def init_datetime(self):
        """初始化日期时间"""
        if self.interval == self.INTERVAL_1min:
            self.start_datetime = max(self.start_datetime, self.DEFAULT_START_DATETIME_1MIN)
        elif self.interval == self.INTERVAL_1d:
            pass
        else:
            raise ValueError(f"interval error: {self.interval}")

    def get_instrument_list(self):
        """获取期货主连合约列表"""
        logger.info(f"获取{self.exchange}期货主连合约列表......")

        try:
            # 获取期货主连合约映射
            df = ak.futures_display_main_sina()
            if self.exchange == "ALL":
                symbols = [v[0] for v in df.values]
            elif self.exchange == "SHFE":
                symbols = [v[0] for v in df.values if v[1].startswith('shfe')]
            elif self.exchange == "DCE":
                symbols = [v[0] for v in df.values if v[1].startswith('dce')]
            elif self.exchange == "CZCE":
                symbols = [v[0] for v in df.values if v[1].startswith('czce')]
            elif self.exchange == "INE":
                symbols = [v[0] for v in df.values if v[1].startswith('ine')]
            else:
                raise ValueError(f"不支持的交易所: {self.exchange}")

            logger.info(f"获取到{self.exchange}交易所{len(symbols)}个期货主连合约")
            return symbols

        except Exception as e:
            logger.error(f"获取期货合约列表失败: {e}")
            return []

    def normalize_symbol(self, symbol: str):
        """标准化期货合约代码"""
        # 将交易所代码作为前缀，确保唯一性
        return f"{self.exchange.lower()}{symbol.upper()}"

    def get_data(
            self,
            symbol: str,
            interval: str,
            start_datetime: pd.Timestamp,
            end_datetime: pd.Timestamp
    ) -> pd.DataFrame:
        """获取期货主连合约数据"""
        try:
            self.sleep()

            # 格式化日期
            start_date = start_datetime.strftime("%Y%m%d")
            end_date = end_datetime.strftime("%Y%m%d")

            # 使用akshare获取期货主连数据
            if interval == "1d":
                # 日线数据 - 使用新浪财经接口
                df = ak.futures_main_sina(symbol=symbol, start_date=start_date, end_date=end_date)
            elif interval == "1min":
                # 分钟线数据
                df = ak.futures_zh_minute_sina(symbol=symbol, start_date=start_date, end_date=end_date)
            else:
                raise ValueError(f"不支持的频率: {interval}")

            if df.empty:
                logger.warning(f"{symbol}数据为空")
                return df
            df.drop(columns=['动态结算价'], axis=1, inplace=True)
            df.columns = ['date', 'open', 'high', 'low', 'close', 'volume', 'position']
            # 处理日期列
            if '日期' in df.columns:
                df['date'] = pd.to_datetime(df['date'])
            df['symbol'] = self.normalize_symbol(symbol)
            return df

        except Exception as e:
            logger.error(f"获取{symbol}数据失败: {e}")
            return pd.DataFrame()


class FutureCollectorCN1d(FutureCollector):
    """中国期货日线数据收集器"""
    pass


class FutureCollectorCN1min(FutureCollector):
    """中国期货分钟线数据收集器"""
    pass


class FutureNormalize(BaseNormalize):
    """期货数据标准化基类"""
    COLUMNS = ["open", "close", "high", "low", "volume"]
    DAILY_FORMAT = "%Y-%m-%d"

    @staticmethod
    def calc_change(df: pd.DataFrame, last_close: float = None) -> pd.Series:
        """计算涨跌幅"""
        df = df.copy()
        _tmp_series = df["close"].ffill()
        _tmp_shift_series = _tmp_series.shift(1)
        if last_close is not None:
            _tmp_shift_series.iloc[0] = float(last_close)
        change_series = _tmp_series / _tmp_shift_series - 1
        return change_series

    @staticmethod
    def normalize_future(
            df: pd.DataFrame,
            calendar_list: list = None,
            date_field_name: str = "date",
            symbol_field_name: str = "symbol",
            last_close: float = None,
    ):
        """期货数据标准化"""
        if df.empty:
            return df

        symbol = df.loc[df[symbol_field_name].first_valid_index(), symbol_field_name]
        columns = copy.deepcopy(FutureNormalize.COLUMNS)
        df = df.copy()

        # 设置日期索引
        df.set_index(date_field_name, inplace=True)
        df.index = pd.to_datetime(df.index)
        df.index = df.index.tz_localize(None)

        # 去除重复日期
        df = df[~df.index.duplicated(keep="first")]

        # 对齐交易日历
        if calendar_list is not None:
            df = df.reindex(
                pd.DataFrame(index=calendar_list)
                .loc[
                    pd.Timestamp(df.index.min()).date(): pd.Timestamp(df.index.max()).date()
                                                         + pd.Timedelta(hours=23, minutes=59)
                ]
                .index
            )

        df.sort_index(inplace=True)

        # 第一次NaN清理：处理异常成交量
        df.loc[(df["volume"] <= 0) | np.isnan(df["volume"]), list(set(df.columns) - {symbol_field_name})] = np.nan

        # 计算涨跌幅
        df["change"] = FutureNormalize.calc_change(df, last_close)

        # 第二次NaN清理：包含change字段
        columns += ["change"]
        df.loc[(df["volume"] <= 0) | np.isnan(df["volume"]), columns] = np.nan

        df[symbol_field_name] = symbol
        df.index.names = [date_field_name]
        return df.reset_index()

    def normalize(self, df: pd.DataFrame) -> pd.DataFrame:
        """标准化期货数据"""
        # 基础标准化
        df = self.normalize_future(df, self._calendar_list, self._date_field_name, self._symbol_field_name)
        return df

    # 新增：中国期货数据标准化基类，实现抽象方法


class FutureNormalizeCN:
    """中国期货数据标准化基类"""

    def _get_calendar_list(self) -> Iterable[pd.Timestamp]:
        """获取中国期货交易日历"""
        return get_calendar_list("ALL")


class FutureNormalizeCN1d(FutureNormalizeCN, FutureNormalize):
    """中国期货日线数据标准化"""
    pass


class FutureNormalizeCN1min(FutureNormalizeCN, FutureNormalize):
    """中国期货分钟线数据标准化"""
    pass


class Run(BaseRun):
    """期货数据收集运行器"""

    def __init__(
            self,
            source_dir=None,
            normalize_dir=None,
            max_workers=1,
            interval="1d",
            region="CN",
            exchange="ALL"
    ):
        """
        Parameters
        ----------
        exchange: str
            交易所代码，支持ALL, SHFE, DCE, CZCE, INE
        """
        super().__init__(source_dir, normalize_dir, max_workers, interval)
        self.region = region
        self.exchange = exchange

    @property
    def collector_class_name(self):
        return f"FutureCollector{self.region.upper()}{self.interval}"

    @property
    def normalize_class_name(self):
        return f"FutureNormalize{self.region.upper()}{self.interval}"

    @property
    def default_base_dir(self) -> [Path, str]:
        return CUR_DIR

    def download_data(
            self,
            max_collector_count=2,
            delay=4,
            start=None,
            end=None,
            check_data_length: int = None,
            limit_nums=None,
            exchange="ALL"
    ):
        """下载期货数据"""
        self.exchange = exchange
        super().download_data(
            max_collector_count,
            delay,
            start,
            end,
            check_data_length,
            limit_nums,
            exchange=exchange
        )

    def download_all_exchanges(
            self,
            max_collector_count=2,
            delay=4,
            start=None,
            end=None,
            check_data_length=None,
            limit_nums=None,
            skip_all=True,  # 新增参数，默认跳过ALL，避免重复下载
    ):
        """逐一下载各个交易所的数据，避免重复下载"""

        if skip_all:
            logger.info("跳过ALL市场下载，避免重复")

        exchanges = [
            ("SHFE", "上海期货交易所"),
            ("DCE", "大连商品交易所"),
            ("CZCE", "郑州商品交易所"),
            ("INE", "上海国际能源交易中心")
        ]

        logger.info("开始逐一下载各交易所期货主连数据...")

        for exchange_code, exchange_name in exchanges:
            logger.info(f"正在下载{exchange_name}({exchange_code})主连数据...")

            # 为每个交易所创建独立的保存目录
            exchange_save_dir = self.source_dir / exchange_code.lower()
            exchange_save_dir.mkdir(parents=True, exist_ok=True)

            # 创建收集器实例
            collector = FutureCollectorCN1d(
                save_dir=exchange_save_dir,
                start=start,
                end=end,
                interval=self.interval,
                max_workers=self.max_workers,
                max_collector_count=max_collector_count,
                delay=delay,
                check_data_length=check_data_length,
                limit_nums=limit_nums,
                exchange=exchange_code
            )

            # 下载数据
            collector.collector_data()
            logger.info(f"{exchange_name}主连数据下载完成")

        logger.info("所有交易所期货主连数据下载完成")

    def normalize_data(
            self,
            date_field_name: str = "date",
            symbol_field_name: str = "symbol",
            **kwargs
    ):
        """标准化期货数据"""
        super().normalize_data(date_field_name, symbol_field_name, **kwargs)

    def normalize_all_exchanges(
            self,
            date_field_name: str = "date",
            symbol_field_name: str = "symbol"
    ):
        """标准化各个交易所的数据"""

        exchanges = ["shfe", "dce", "czce", "ine"]

        for exchange in exchanges:
            logger.info(f"正在标准化{exchange}期货数据...")

            # 源数据目录
            exchange_source_dir = self.source_dir / exchange
            if not exchange_source_dir.exists():
                logger.warning(f"{exchange}源数据目录不存在，跳过")
                continue

                # 标准化数据目录
            exchange_normalize_dir = self.normalize_dir / exchange
            exchange_normalize_dir.mkdir(parents=True, exist_ok=True)

            # 使用 Normalize 类进行目录级别标准化
            normalizer = Normalize(
                source_dir=exchange_source_dir,
                target_dir=exchange_normalize_dir,
                normalize_class=FutureNormalizeCN1d,
                max_workers=self.max_workers,
                date_field_name=date_field_name,
                symbol_field_name=symbol_field_name
            )
            # 执行标准化
            normalizer.normalize()
            logger.info(f"{exchange}期货数据标准化完成")


if __name__ == "__main__":
    fire.Fire(Run)
