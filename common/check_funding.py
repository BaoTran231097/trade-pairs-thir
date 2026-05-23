import requests


def check_funding_alignment(
    base_symbol: str,
    hedge_symbol: str,
    base_side: str,
    hedge_side: str
):

    url = "https://fapi.binance.com/fapi/v1/premiumIndex"

    try:
        data = requests.get(url, timeout=10).json()

        funding = {}

        for item in data:
            symbol = item["symbol"]

            if symbol in {base_symbol, hedge_symbol}:
                funding[symbol] = float(item["lastFundingRate"])

        if len(funding) != 2:
            return False, None, None, None

        base_fund = funding[base_symbol]
        hedge_fund = funding[hedge_symbol]

        # =========================
        # funding difference %
        # =========================
        diff_pct = (
            abs(base_fund - hedge_fund)
            / max(abs(base_fund), abs(hedge_fund), 1e-8)
        ) * 100

        if diff_pct==0:
            return True, None, None, None
        # =========================
        # who has larger funding
        # =========================
        higher_symbol = (
            base_symbol
            if base_fund > hedge_fund
            else hedge_symbol
        )

        # =========================
        # strategy condition
        # =========================
        condition = False

        # LONG side should have HIGHER funding
        if (
            base_side.upper() == "BUY"
            and base_fund > hedge_fund
        ):
            condition = True

        if (
            hedge_side.upper() == "BUY"
            and hedge_fund > base_fund
        ):
            condition = True

        return condition, base_fund, hedge_fund, round(diff_pct, 2)

    except Exception as e:
        return False, None, None, None

# def check_funding_alignment(base_symbol: str, hedge_symbol: str, base_side: str, hedge_side: str, threshold=0.3):
#     """
#     base_symbol: "BTCUSDC" or "ETHUSDC"
#     hedge_symbol: "BTCUSDC" or "ETHUSDC"
#     base_side: "BUY" or "SELL" -> side of BASE symbol
#     hedge_side: "BUY" or "SELL" -> side of HEDGE symbol
#     """

#     url = "https://fapi.binance.com/fapi/v1/premiumIndex"
#     symbols = {base_symbol, hedge_symbol}
#     funding = {}

#     try:
#         data = requests.get(url, timeout=10).json()

#         for item in data:
#             if item["symbol"] in symbols:
#                 funding[item["symbol"]] = float(item["lastFundingRate"])

#         if len(funding) != 2:
#             return False, None, None, None

#         base_fund = funding[base_symbol]
#         hedge_fund = funding[hedge_symbol]

#         # ======================
#         # FUNDING SPREAD %
#         # ======================
#         diff_ratio = abs(base_fund - hedge_fund) / max(abs(base_fund), abs(hedge_fund))
#         cond_1 = diff_ratio <= threshold
#         if cond_1:
#             return cond_1, base_fund, hedge_fund, diff_ratio
#         else:
#             # ======================
#             # SIDE CONDITION
#             # ======================
#             cond_2 = (base_side.upper() == "SELL" and base_fund < hedge_fund)
#             if cond_2:
#                 return cond_2, base_fund, hedge_fund, diff_ratio
#             cond_3 = (hedge_side.upper() == "SELL" and hedge_fund < base_fund)
#             if cond_3:
#                 return cond_3, base_fund, hedge_fund, diff_ratio
#             return False, None, None, None

#     except Exception as e:
#         print("Error:", e)
#         return False, None, None, None



# def check_funding_alignment(
#     base_symbol: str,
#     hedge_symbol: str,
#     base_side: str,
#     hedge_side: str,
# ):

#     url = "https://fapi.binance.com/fapi/v1/premiumIndex"

#     try:
#         data = requests.get(url, timeout=10).json()

#         funding = {}

#         for item in data:
#             symbol = item["symbol"]

#             if symbol in {base_symbol, hedge_symbol}:
#                 funding[symbol] = float(item["lastFundingRate"])

#         if len(funding) != 2:
#             return {
#                 "ok": False,
#                 "reason": "missing funding data"
#             }

#         base_fund = funding[base_symbol]
#         hedge_fund = funding[hedge_symbol]

#         # =========================
#         # funding difference %
#         # =========================
#         diff_pct = (
#             abs(base_fund - hedge_fund)
#             / max(abs(base_fund), abs(hedge_fund), 1e-8)
#         ) * 100

#         # =========================
#         # who has larger funding
#         # =========================
#         higher_symbol = (
#             base_symbol
#             if base_fund > hedge_fund
#             else hedge_symbol
#         )

#         # =========================
#         # strategy condition
#         # =========================
#         condition = False

#         # LONG side should have HIGHER funding
#         if (
#             base_side.upper() == "BUY"
#             and base_fund > hedge_fund
#         ):
#             condition = True

#         if (
#             hedge_side.upper() == "BUY"
#             and hedge_fund > base_fund
#         ):
#             condition = True

#         return {
#             "ok": condition,
#             "base_symbol": base_symbol,
#             "hedge_symbol": hedge_symbol,
#             "base_funding": base_fund,
#             "hedge_funding": hedge_fund,
#             "higher_funding_symbol": higher_symbol,
#             "funding_diff_pct": round(diff_pct, 2),
#         }

#     except Exception as e:
#         return {
#             "ok": False,
#             "error": str(e)
#         }

