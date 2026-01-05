# Smart Money Tracker - Quick Start Guide

Get up and running in 5 minutes.

## What is This?

A system that **automatically identifies winning traders** on Polymarket and **alerts you when they make new trades**.

Instead of guessing which wallets might have insider info, this tracks wallets with **proven track records** (60%+ win rate over 10+ trades) and notifies you instantly when they enter new positions.

## Installation

```bash
cd polymarket
pip install -r requirements.txt
```

## Fastest Start (Console Alerts)

```bash
cd smart_money_tracker
python example.py
```

That's it! The system will:
1. ✅ Track active politics markets
2. ✅ Collect trade data in real-time
3. ✅ Identify high-performing wallets
4. ✅ Print alerts to console when they trade

## Add Discord Notifications

1. Create a Discord webhook:
   - Server Settings → Integrations → Webhooks → New Webhook
   - Copy the webhook URL

2. Edit `example.py` and uncomment these lines:
   ```python
   discord_webhook = "YOUR_WEBHOOK_URL_HERE"
   discord_handler = await discord_notification_handler(discord_webhook)
   tracker.add_notification_handler(discord_handler)
   ```

3. Run it:
   ```bash
   python example.py
   ```

## Command Line Usage

```bash
# Basic
python -m tracker

# With Discord
python -m tracker --discord-webhook "https://discord.com/api/webhooks/..."

# Track specific market types
python -m tracker --tags Politics Crypto

# Track high-volume markets only
python -m tracker --min-volume 50000
```

## What You'll See

### On Startup

```
🎯 Smart Money Tracker - Example Script
================================================================================
📊 Starting tracker with following settings:
  - Market Tags: ['Politics']
  - Min Volume: $10,000
  - Min Trade Size: $100
  - Backfill: 7 days

⏳ Initializing... (this may take a minute)

📈 System Statistics:
================================================================================
Total Wallets: 1,247
Tracked High Performers: 18
Total Trades: 4,523
Active Markets: 45
Alerts Sent: 0

🏆 Top 10 Performers:
================================================================================
Rank  Wallet              Score     Win Rate    Trades    Profit      
--------------------------------------------------------------------------------
1     0x1a2b3c4d5e6f...  78.5/100  72.7%       22        $12,450     
2     0x9f8e7d6c5b4a...  76.2/100  68.4%       19        $8,920      
3     0x3c4d5e6f7a8b...  74.1/100  66.7%       27        $15,200     
...
```

### When an Alert Fires

```
================================================================================
🎯 SMART MONEY ALERT
================================================================================
Wallet: 0x1a2b3c4d5e6f7a8b9c0d...
Performance: 72.7% win rate (22 trades, $12,450 profit)

Action: Bought $5,000 of YES
Market: Will Donald Trump win the 2024 election?
Time: 2024-01-04 15:30:45
================================================================================
```

## Understanding the Output

### Composite Score (0-100)

Combines multiple metrics:
- **Win rate** (overall and recent)
- **Trade volume** (more trades = more reliable)
- **Profit factor** (total wins / total losses)
- **Consistency** (avoids long losing streaks)
- **Risk-adjusted returns** (Sharpe-like ratio)

A score of 70+ indicates an elite trader.

### When Do Alerts Fire?

An alert is generated when **all** of these conditions are met:
1. ✅ Wallet has 60%+ win rate
2. ✅ Wallet has 10+ resolved trades
3. ✅ Wallet makes a trade ≥ $1,000
4. ✅ Composite score ≥ 65/100

## Customization

### Track Different Markets

```python
market_filters = {
    'tags': ['Crypto', 'Business'],  # Change tags
    'min_volume': 50000,             # Higher volume threshold
    'limit': 100                     # More markets
}
```

### Adjust Alert Threshold

```python
tracker = SmartMoneyTracker(
    min_trade_size=500.0  # Alert on trades ≥ $500
)
```

### Change Performance Criteria

Edit these in your script:
```python
MIN_TRADES = 20           # Require more trades
MIN_WIN_RATE = 0.70       # Require higher win rate
MIN_COMPOSITE_SCORE = 75  # Require higher score
```

## Next Steps

1. **Let it run for 24-48 hours** to collect data
2. **Check the database** to see accumulated stats
3. **Review alerts** and see if high performers are making smart trades
4. **Adjust thresholds** based on your preferences

## Common Questions

**Q: How long before I see alerts?**  
A: If there are existing high performers in the tracked markets, you could see alerts within minutes. Otherwise, it may take 1-2 days to identify consistent winners.

**Q: Can I track all markets?**  
A: Yes, but we recommend starting with specific tags (Politics, Crypto, etc.) to keep data manageable.

**Q: Does this guarantee profits?**  
A: No. Past performance doesn't guarantee future results. This is a tool for information only.

**Q: Can I run this 24/7?**  
A: Yes. The system is designed for continuous operation and will automatically reconnect if disconnected.

**Q: How much data does it use?**  
A: ~1-5 Mbps sustained. Database grows ~1MB per 10,000 trades.

## Troubleshooting

**"No markets found to track"**
- Check your internet connection
- Try removing the `tags` filter
- Lower `min_volume` threshold

**"No high performers identified yet"**
- System needs more data - let it run longer
- Lower `MIN_WIN_RATE` to 0.55
- Lower `MIN_TRADES` to 5

**WebSocket disconnecting**
- Normal - system auto-reconnects
- Check firewall/proxy settings if persistent

## Support

For detailed documentation, see:
- `README.md` - Full documentation
- `USAGE_EXAMPLES.md` - Code examples
- Source code comments

## License

MIT - Use freely, modify as needed.

---

**Ready to track smart money? Run `python example.py` now!** 🚀
