# Conceptual Python WebSocket Code
async def watch_trades(token_ids):
    uri = "wss://ws-subscriptions-clob.polymarket.com/ws/"
    async with websockets.connect(uri) as websocket:
        # Subscribe to specific markets
        payload = {
            "type": "subscribe",
            "channel": "market",
            "token_ids": token_ids
        }
        await websocket.send(json.dumps(payload))
        
        async for message in websocket:
            data = json.loads(message)
            if data['event_type'] == 'last_trade_price':
                check_for_whale(data)