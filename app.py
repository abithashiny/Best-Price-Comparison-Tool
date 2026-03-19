import os
from flask import Flask, request, jsonify, render_template
import requests
import random
from datetime import datetime, timedelta
from groq import Groq
from dotenv import load_dotenv


load_dotenv()


app = Flask(__name__)

API_URL = "https://real-time-product-search.p.rapidapi.com/search-v2"

HEADERS = {
    "X-RapidAPI-Key": os.getenv("RAPIDAPI_KEY"),
    "X-RapidAPI-Host": "real-time-product-search.p.rapidapi.com"
}

# ✅ Wishlist storage (simple backend memory)
wishlist = []

# 🔍 Search API
@app.route('/')
def home():
    return render_template('index.html')


# 🔍 Search API
@app.route('/search')
def search():
    query = request.args.get('q')

    params = {
        "q": query,
        "country": "in",
        "language": "en",
        "limit": "20"
    }

    response = requests.get(API_URL, headers=HEADERS, params=params)
    data = response.json()

    items = data.get("data", {}).get("products", [])

    results = []

    for item in items:
        offer = item.get("offer", {})

        results.append({
            "name": item.get("product_title"),
            "price": offer.get("price", "Not available"),
            "store": offer.get("store_name", "Unknown"),
            "link": offer.get("offer_page_url", item.get("product_page_url")),
            "image": item.get("product_photos", [""])[0]
        })

    return jsonify(results)

# ❤️ Add to wishlist
@app.route('/add_to_wishlist', methods=['POST'])
def add_to_wishlist():
    data = request.json

    if data not in wishlist:
        wishlist.append(data)

    return jsonify({"message": "Added"})


# 📥 Get wishlist
@app.route('/get_wishlist')
def get_wishlist():
    return jsonify(wishlist)


# ❌ Remove from wishlist
@app.route('/remove_from_wishlist', methods=['POST'])
def remove_from_wishlist():
    data = request.json

    global wishlist
    wishlist = [
        item for item in wishlist
        if not (item['name'] == data['name'] and item['store'] == data['store'])
    ]

    return jsonify({"message": "Removed"})


@app.route('/get-price-forecast', methods=['POST'])
def get_price_forecast():
    data = request.get_json()

    product_name = data.get('product_name')
    price = data.get('price')

    # clean price
    try:
        current_price = float(price.replace('₹','').replace(',',''))
    except:
        current_price = 50000  # fallback

    # generate months
    def generate_months(past=True):
        months = []
        today = datetime.now()

        for i in range(12):
            if past:
                date = today - timedelta(days=30*(11-i))
            else:
                date = today + timedelta(days=30*(i+1))

            months.append(date.strftime("%b %Y"))
        return months

    past_prices = []
    future_prices = []

    # 🔥 past trend
    base_price = current_price * 0.85
    for i in range(12):
        progress = i / 11
        trend = base_price + (current_price - base_price) * progress
        noise = random.uniform(0.97, 1.03)
        past_prices.append(round(trend * noise, 2))

    # 🔥 future trend
    for i in range(12):
        progress = i / 11
        trend = current_price * (0.9 ** (progress + 1))
        noise = random.uniform(0.98, 1.02)
        future_prices.append(round(trend * noise, 2))

    return jsonify({
        "product": product_name,
        "past": {
            "months": generate_months(True),
            "prices": past_prices
        },
        "future": {
            "months": generate_months(False),
            "prices": future_prices
        }
    })

@app.route('/trend')
def trend_page():
    return render_template('trend.html')



client = Groq(api_key=os.getenv("GROQ_API_KEY"))

@app.route('/chat', methods=['POST'])
def chat():
    data = request.get_json()

    user_message = data.get("message")
    products = data.get("products", [])

    # 🔥 format product info
    product_text = ""
    for p in products[:5]:  # limit to 5
        product_text += f"{p['store']} - {p['price']}\n"

    try:
        response = client.chat.completions.create(
            model="llama-3.1-8b-instant",
            messages=[
                {
                    "role": "system",
                    "content": f"""
You are a smart price comparison assistant.

You MUST:
- Use real product prices provided
- Identify the BEST (lowest) price
- Compare across stores
- Give final decision: BUY NOW or WAIT

Product Prices:
{product_text}

Keep answer SHORT and REALISTIC like:
Best price: ₹17,899 (Store)
Recommendation: BUY NOW
Reason: Lowest price currently available
"""
                },
                {
                    "role": "user",
                    "content": user_message
                }
            ]
        )

        reply = response.choices[0].message.content

        return jsonify({"reply": reply})

    except Exception as e:
        print("ERROR:", e)
        return jsonify({"reply": "⚠️ AI failed"})
    
import requests

@app.route('/ai-summary', methods=['POST'])
def ai_summary():
    ctx = request.json.get('context', {})
    
    prompt = f"""Write a single concise paragraph (3-4 sentences) summarising this product's price intelligence. Be specific with numbers. No headers, no bullets.

Product: {ctx['product']}
Current price: ₹{ctx['current_price']}
12-month low: ₹{ctx['min_price']}, high: ₹{ctx['max_price']}, avg: ₹{ctx['avg_price']}
Forecast (12mo): ₹{ctx['forecast_price']} ({ctx['trend']})
Potential saving: ₹{ctx['saveable']} ({ctx['drop_percent']}%)"""

    res = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={
            "Authorization": "Bearer YOUR_GROQ_API_KEY",
            "Content-Type": "application/json"
        },
        json={
            "model": "llama-3.1-8b-instant",  # free & fast
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 300
        }
    )
    data = res.json()
    summary = data['choices'][0]['message']['content']
    return jsonify({"summary": summary})


port = int(os.environ.get("PORT", 5000))


if __name__ == '__main__':
    app.run(host="0.0.0.0", port=port)