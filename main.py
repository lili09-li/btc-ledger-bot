# BTC Ledger bot: diversified buy-and-hold.
#
# Strategy (see STRATEGY.md): on the first well-formed candle line seen for
# each of ETH, SOL and RAY, buy 33% of total holdings in that asset, then
# hold it to the end of the window. No other trades. Three trades total.
#
# Why: on 15-minute candles the three assets drift up against BTC but their
# step-to-step returns mean-revert, and every round trip costs 0.6% in fees,
# so frequent trading loses money. Splitting the 1 BTC evenly across the
# three assets captures the drift while diversifying each asset's drawdown,
# and the score (final BTC x (1 - worst drawdown)) rewards exactly that.
#
# The bot is deliberately dependency-free: no imports at all. It reads
# newline-delimited JSON lines on stdin and answers one JSON line per line
# on stdout. It only needs each line's asset name, close time, open and
# close, so it extracts those with plain string operations instead of a
# JSON parser. It keeps a small mirror of the ledger (BTC balance,
# quantities, pending buys) so a buy is only sent when the cash is actually
# there, and so an asset whose first candle arrives late is still bought
# when cash allows. No randomness, no clock, no network, no environment
# reads: two runs on the same candles give byte-identical answers.
#
# Protocol (agent-fun/btc-ledger/v1): one line in per candle, one line out
# per line in, in lockstep; stdin closes after the last line, then exit.

STEP_MS = 15 * 60 * 1000
PBTC = 10 ** 12
ASSETS = ("ETH", "SOL", "RAY")
BUY_PCT = 33


def parse_u64(text):
    # A decimal integer string of at most 20 digits, or None.
    if text is None or len(text) == 0 or len(text) > 20:
        return None
    value = 0
    for ch in text:
        if ch < "0" or ch > "9":
            return None
        value = value * 10 + (ord(ch) - 48)
    return value


def str_field(line, name):
    # The value of "name":"..." (a JSON string) in a flat object, or None.
    key = '"' + name + '":"'
    at = line.find(key)
    if at < 0:
        return None
    start = at + len(key)
    end = line.find('"', start)
    if end < 0:
        return None
    return line[start:end]


def num_field(line, name):
    # The value of "name":<digits> (a JSON number) in a flat object, or None.
    key = '"' + name + '":'
    at = line.find(key)
    if at < 0:
        return None
    start = at + len(key)
    end = start
    while end < len(line) and "0" <= line[end] <= "9":
        end += 1
    if end == start:
        return None
    return parse_u64(line[start:end])


def main():
    inp = open(0, "r", errors="replace")
    btc = PBTC
    qty = {"ETH": 0, "SOL": 0, "RAY": 0}
    latest = {}
    pending = {}  # asset -> (spend_pbtc, decided_t)
    bought = set()
    while True:
        line = inp.readline()
        if not line:
            return
        line = line.rstrip("\r\n")
        asset = str_field(line, "asset")
        if asset not in ASSETS:
            print('{"action":"hold"}', flush=True)
            continue
        t = num_field(line, "t")
        open_p = parse_u64(str_field(line, "open"))
        close_p = parse_u64(str_field(line, "close"))
        if t is None or open_p is None or open_p <= 0 or close_p is None or close_p <= 0:
            print('{"action":"hold"}', flush=True)
            continue
        # A pending buy for this asset fills at this candle's open when
        # this is the very next step after it was decided; after a gap
        # the order is rejected and the asset can be bought again later.
        pend = pending.get(asset)
        if pend is not None:
            spend, decided_t = pend
            if t == decided_t + STEP_MS:
                qty[asset] += spend * 9970 // 10000 * PBTC // open_p
                btc -= spend
                bought.add(asset)
            del pending[asset]
        latest[asset] = close_p
        if asset in bought or asset in pending:
            print('{"action":"hold"}', flush=True)
            continue
        # Total holdings E: BTC plus positions at latest closes.
        equity = btc
        for other in ASSETS:
            if qty[other] > 0 and other in latest:
                equity += qty[other] * latest[other] // PBTC
        spend = equity * BUY_PCT // 100
        waiting = 0
        for other_spend, _t in pending.values():
            waiting += other_spend
        if spend <= 0 or spend > btc - waiting:
            # Not enough free cash right now (for example this asset's
            # first candle arrived after the others already filled):
            # hold and try again on its next line.
            print('{"action":"hold"}', flush=True)
            continue
        pending[asset] = (spend, t)
        print('{"action":"buy","pct":33}', flush=True)


main()
