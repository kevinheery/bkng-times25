#!/usr/bin/env python3
"""Simple server that serves the app and proxies Yahoo Finance API requests."""

import http.server
import json
import os
import time
import urllib.request
import urllib.parse

PORT = int(os.environ.get('PORT', 3000))
PUBLIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'public')

YAHOO_HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)',
    'Accept': 'application/json',
}


def yahoo_fetch(url):
    req = urllib.request.Request(url, headers=YAHOO_HEADERS)
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode())


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=PUBLIC_DIR, **kwargs)

    def do_GET(self):
        if self.path.startswith('/api/chart'):
            self.handle_chart()
        elif self.path.startswith('/api/stats'):
            self.handle_stats()
        else:
            super().do_GET()

    def handle_chart(self):
        qs = urllib.parse.urlparse(self.path).query
        params = urllib.parse.parse_qs(qs)
        range_ = params.get('range', ['1d'])[0]
        interval = params.get('interval', ['2m'])[0]
        url = f'https://query1.finance.yahoo.com/v8/finance/chart/BKNG?interval={interval}&range={range_}&includePrePost=false'
        try:
            data = yahoo_fetch(url)
            self.send_json(data)
        except Exception as e:
            self.send_json({'error': str(e)}, status=500)

    def handle_stats(self):
        """Fetch P/E, Mkt Cap from Yahoo timeseries + avg volume from historical chart."""
        try:
            now = int(time.time())
            past = now - 86400 * 90

            # Get P/E and Mkt Cap from fundamentals timeseries
            ts_url = (
                f'https://query1.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/BKNG'
                f'?symbol=BKNG&type=trailingPeRatio,trailingMarketCap&period1={past}&period2={now}'
            )
            ts_data = yahoo_fetch(ts_url)

            pe = None
            mkt_cap = None
            for item in ts_data.get('timeseries', {}).get('result', []):
                if 'trailingPeRatio' in item and item['trailingPeRatio']:
                    pe = item['trailingPeRatio'][-1]['reportedValue']['raw']
                if 'trailingMarketCap' in item and item['trailingMarketCap']:
                    mkt_cap = item['trailingMarketCap'][-1]['reportedValue']['raw']

            # Get avg volume from 3-month daily chart
            vol_url = 'https://query1.finance.yahoo.com/v8/finance/chart/BKNG?interval=1d&range=3mo&includePrePost=false'
            vol_data = yahoo_fetch(vol_url)
            volumes = vol_data['chart']['result'][0]['indicators']['quote'][0]['volume']
            valid_vols = [v for v in volumes if v is not None]
            avg_vol = sum(valid_vols) / len(valid_vols) if valid_vols else None

            self.send_json({
                'pe': pe,
                'mktCap': mkt_cap,
                'avgVolume': avg_vol,
            })
        except Exception as e:
            self.send_json({'error': str(e)}, status=500)

    def send_json(self, data, status=200):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', len(body))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        if '/api/' in str(args[0]):
            print(f'  API: {args[0]}')


if __name__ == '__main__':
    print(f'BKNG x25 app running at http://localhost:{PORT}')
    server = http.server.HTTPServer(('', PORT), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\nShutting down.')
        server.shutdown()
