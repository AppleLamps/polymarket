import requests

def get_niche_markets():
    # Fetch active events that are NOT closed
    url = "https://gamma-api.polymarket.com/events?active=true&closed=false&limit=100"
    response = requests.get(url).json()
    
    niche_markets = []
    for event in response:
        # Filter logic: Look for specific tags or low volume events
        # Example: Exclude 'Sports' (Tag ID usually known) or 'Crypto'
        if "Politics" in [tag['label'] for tag in event.get('tags', [])]:
            for market in event['markets']:
                niche_markets.append(market['clobTokenIds'][0]) # Get the 'Yes' token ID
                
    return niche_markets