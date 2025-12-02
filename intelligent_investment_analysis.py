import json, time, uuid, datetime
from yahoofinancials import YahooFinancials


class StockAnaylsis(YahooFinancials):

    def __init__(self, symbol):
        super().__init__(symbol)
        self.symbol = symbol

    # Pull Company Size
    def pull_company_size(self): #Works

        market_value = self.get_num_shares_outstanding() * self.get_current_price()
        # print("Market value: $ {:,}".format(market_value))

        if market_value < 3400000000:
            return False

        return True

    # Pull Curret Assets to current Liabilities Ratio
    def pullFinancialCondition(self): #Works

        balance_sheet_data_qt = self.get_financial_stmts('annual', 'balance')
        dates = balance_sheet_data_qt['balanceSheetHistory'][self.symbol]
        #input(dates)

        for d in dates:

            for date in d:
                total_current_assets = d[date]['currentAssets']
                total_current_liabilities = d[date]['currentLiabilities']
                assetsToLiabilitiesRatio = total_current_assets / total_current_liabilities

                print("{} Assets To Liability Ratio: {:.2f}".format(date, assetsToLiabilitiesRatio))
                if assetsToLiabilitiesRatio < 2:
                    return False
                return True

    # Pull Earnings History (Over 20 years)
    def pullEarningsStability(self): #Works

        EPS = self.get_stock_earnings_data()
        #print(EPS)
        for earnings in EPS[self.symbol]['financialsChart']['yearly']:
            # print("Earnigns For {} : ${:,}".format(earnings['date'], earnings['earnings']))

            if earnings['earnings'] < 0:
                return False

        return True

    # Pull Dividends History
    def pullDividendRecord(self): #Works

        dividends = self.get_dividend_rate()
        # print("Dividend :{}".format(dividends))
        if dividends == None:
            return False
        return True

    # Pull PE Ratio
    def pullPERatio(self): #Works

        pe_ratio = self.get_pe_ratio()
        # print("Price To Earnings Ratio {}".format(pe_ratio))
        if pe_ratio > 15:
            return False

        return True

    # Pull P/B Ratio
    """
    FAILS
    """
    # def pullPrice2BookRatio(self): #FAILS
    #
    #     price2bookratio = self.get_current_price() / self.get_book_value_overriden()
    #     # print("Price To Book Ratio {}".format(price2bookratio))
    #
    #     if price2bookratio < 2.85:
    #         return True
    #
    #     return False

    def pullPrice2BookRatio(self):
        # Get the latest annual balance sheet data
        balance_sheet_data_qt = self.get_financial_stmts('annual', 'balance')
        dates = balance_sheet_data_qt['balanceSheetHistory'][self.symbol]
        #print(dates)
        latest_balance_sheet = dates[-1]['2022-12-31']

        # Extract relevant values
        total_assets = latest_balance_sheet['totalAssets']
        total_liabilities = latest_balance_sheet['totalLiabilitiesNetMinorityInterest']

        # Calculate book value per share
        book_value_per_share = (total_assets - total_liabilities) / self.get_num_shares_outstanding()

        # Calculate P/B ratio
        pb_ratio = self.get_current_price() / book_value_per_share

        print("Book Value per Share: {:.2f}".format(book_value_per_share))
        print("Price To Book Ratio: {:.2f}".format(pb_ratio))

        # Your threshold for validation
        if pb_ratio < 2.85:
            return True

        return False


    def validate(self):
        print("ANALYZING {}".format(self.symbol))
        if (self.pullFinancialCondition() and self.pull_company_size()
                and self.pullDividendRecord() and self.pullEarningsStability() and self.pullPrice2BookRatio() and
                self.pullPERatio()):
            return True

        return False

    def __str__(self):

        return "{}".format(self.symbol)


# TODO implement
#List of ALl Tickers https://github.com/rreichel3/US-Stock-Symbols/blob/main/all/all_tickers.txt
with open('tickers.txt') as f:
    symbols = f.readlines()

print("Starting")
for s in symbols:

    stock = StockAnaylsis(s)
    now = datetime.datetime.now()

    now = now.strftime("%Y-%m-%d %H:%M:%S")
    name = stock.get_stock_quote_type_data()[stock.symbol]['longName']
    print("Next Stock")
    if stock.validate():
        with open('tickers_validated.txt', 'a') as f:
            # Your code to write to the file goes here
            print("{} -{}".format(stock.symbol, name))
            f.write("{} -{}".format(stock.symbol, name))
    # if stock.validate():
    #     print("{} - {} VALIDATED".format(name, stock))


