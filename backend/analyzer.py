import os, re, time, random, math, json, asyncio
from typing import List, Tuple, Dict, Any
import requests
from bs4 import BeautifulSoup
import numpy as np
import pandas as pd
import io
import base64
import matplotlib.pyplot as plt
import seaborn as sns

# Optional imports (Playwright) - lazy import inside functions
try:
    from playwright.async_api import async_playwright
except Exception:
    async_playwright = None

# Google API
from googleapiclient.discovery import build

# ---------- API Keys (Hardcoded) ----------
HF_API_TOKEN = ""
YOUTUBE_API_KEY = ""

HEADERS_HF = {"Authorization": f"Bearer {HF_API_TOKEN}"} if HF_API_TOKEN else None

# ---------- Helpers ----------
def clean_text(text: str) -> str:
    if not isinstance(text, str): return ""
    t = text.strip()
    t = re.sub(r"http\S+|www\.\S+|@\S+", "", t)
    t = re.sub(r"[^A-Za-z0-9\s\.\,\!\?\:\'\-★☆]", " ", t)
    t = re.sub(r"\s+", " ", t)
    return t.strip()

def safe_get(url: str, timeout: int = 12) -> requests.Response | None:
    headers = {"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    try:
        r = requests.get(url, headers=headers, timeout=timeout)
        time.sleep(0.6 + random.random()*0.6)
        return r
    except Exception:
        return None

def extract_product_name_from_url(url: str) -> str:
    try:
        r = safe_get(url)
        if r and r.status_code == 200:
            soup = BeautifulSoup(r.text, "lxml")
            title = soup.title.string if soup.title else ""
            if title:
                t = re.split(r"[-|–|:|—|•]", title)[0].strip()
                if len(t.split()) >= 2:
                    return t
    except Exception:
        pass
    try:
        name = url.rstrip("/").split("/")[-1]
        name = re.sub(r"[-_0-9]+", " ", name)
        name = re.sub(r"\.html|\.php", "", name)
        name = re.sub(r"\s+", " ", name).strip()
        return name or url
    except Exception:
        return url

# ---------- Review extraction ----------
def _extract_reviews_from_soup(soup: BeautifulSoup, max_items: int = 200) -> Tuple[List[str], List[str]]:
    section_candidates = []
    for heading in soup.find_all(["h1","h2","h3","h4","h5"], string=True):
        text = heading.get_text(" ", strip=True).lower()
        if re.search(r"(review|reviews|customer|testimonial|feedback|ratings|comments|verified buyer|verified purchase)", text):
            section_candidates.append(heading.find_parent(["div","section","article","ul","ol"]) or heading.parent)
    if not section_candidates:
        for div in soup.find_all(["div","section","article"], recursive=True):
            if re.search(r"(review|testimonial|feedback|customer|rating|comment|bv-content|yotpo|okendo|powerreviews|loox|jdgm)", div.get_text(" ", strip=True).lower()):
                section_candidates.append(div)
                break
    if not section_candidates:
        return [], []
    review_section = section_candidates[0]

    review_selectors = [
        '.review', '.customer-review', '.product-review', '.review-text', '.review-body', '.comment-text',
        '[class*=review-item]', '[class*=review-content]', '[class*=testimonial]', '[id*=reviews] .text',
        '.a-section.review', '.spr-review-content', '.woocommerce-review__comment', '.jdgm-rev__body'
    ]
    reviews = []
    for sel in review_selectors:
        try:
            found = review_section.select(sel)
        except Exception:
            found = []
        for f in found:
            txt = f.get_text(" ", strip=True)
            if txt and len(txt.split()) > 3:
                reviews.append(clean_text(txt))
        if len(reviews) >= 20:
            break

    if len(reviews) < 10:
        keywords = ["i bought", "this product", "recommend", "amazing", "love", "hate", "great", "excellent", "poor", "would buy again"]
        for el in review_section.find_all(["p","li","div","span"]):
            txt = el.get_text(" ", strip=True)
            if txt and len(txt.split()) > 3 and any(k in txt.lower() for k in keywords):
                reviews.append(clean_text(txt))
            if len(reviews) >= max_items:
                break

    ratings = []
    for tag in review_section.find_all(attrs={"aria-label": re.compile(r'\d(\.\d)? out of \d stars')}):
        ratings.append(tag.get("aria-label"))
    reviews = list(dict.fromkeys(reviews))[:max_items]
    return reviews, ratings

# ---------- Playwright fallback ----------
async def _scrape_reviews_with_playwright_async(url: str, max_items: int = 200) -> Tuple[List[str], List[str]]:
    if async_playwright is None:
        return [], []
    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True, args=["--no-sandbox"])
            page = await browser.new_page()
            await page.goto(url, timeout=30000)
            await asyncio.sleep(3)
            html = await page.content()
            await browser.close()
            soup = BeautifulSoup(html, "lxml")
            return _extract_reviews_from_soup(soup, max_items)
    except Exception:
        return [], []

async def scrape_reviews_from_page(url: str, max_items: int = 200):
    r = safe_get(url)
    if r and r.status_code == 200:
        soup = BeautifulSoup(r.text, "lxml")
        reviews, ratings = _extract_reviews_from_soup(soup, max_items=max_items)
        if reviews: return reviews, ratings
    return await _scrape_reviews_with_playwright_async(url, max_items=max_items)

# ---------- YouTube Comments ----------
def fetch_youtube_comments(product_name: str, max_comments: int = 50) -> list:
    if not YOUTUBE_API_KEY:
        print("⚠️ YouTube API key not set")
        return []
    comments = []
    try:
        youtube = build("youtube", "v3", developerKey=YOUTUBE_API_KEY)
        search_response = youtube.search().list(
            q=product_name,
            part="id",
            type="video",
            maxResults=3
        ).execute()
        video_ids = [item["id"]["videoId"] for item in search_response.get("items", [])]

        for vid in video_ids:
            next_page_token = None
            while len(comments) < max_comments:
                response = youtube.commentThreads().list(
                    part="snippet",
                    videoId=vid,
                    maxResults=min(100, max_comments - len(comments)),
                    pageToken=next_page_token,
                    textFormat="plainText"
                ).execute()

                for item in response.get("items", []):
                    txt = item["snippet"]["topLevelComment"]["snippet"]["textDisplay"]
                    if txt.strip():
                        comments.append(txt.strip())
                        if len(comments) >= max_comments:
                            break

                next_page_token = response.get("nextPageToken")
                if not next_page_token or len(comments) >= max_comments:
                    break

    except Exception as e:
        print("YouTube fetch error:", e)

    return comments[:max_comments]

# ---------- HuggingFace sentiment ----------
def _hf_request(API_URL: str, text: str, retries:int=3, timeout:int=30):
    if not HEADERS_HF: return None
    if not text.strip(): return None
    payload = {"inputs": text}
    for attempt in range(retries):
        try:
            res = requests.post(API_URL, headers=HEADERS_HF, json=payload, timeout=timeout)
            if res.status_code == 200: return res.json()
            elif res.status_code == 503: time.sleep(2 + attempt)
        except Exception: time.sleep(1)
    return None

def hf_sentiment(texts: List[str]) -> List[Dict[str,Any]]:
    API_URL = "https://api-inference.huggingface.co/models/cardiffnlp/twitter-roberta-base-sentiment"
    if not HEADERS_HF:
        return [{"label":"NEUTRAL","score":0.7} for _ in texts]
    out = []
    for t in texts:
        res = _hf_request(API_URL, t, retries=2)
        lbl, sc = "NEUTRAL", 0.0
        if res and isinstance(res, list) and len(res)>0:
            try:
                lbl = res[0].get("label","NEUTRAL")
                sc = float(res[0].get("score",0))
            except Exception:
                pass
        label_map = {"LABEL_0":"NEGATIVE","LABEL_1":"NEUTRAL","LABEL_2":"POSITIVE"}
        out.append({"label": label_map.get(lbl,lbl), "score": sc})
    return out

# ---------- Analysis ----------
def sentiment_label_to_num(label: str, score: float) -> float:
    if label.upper().startswith("POS"): return 1.0 * float(score)
    if label.upper().startswith("NEG"): return -1.0 * float(score)
    return 0.0

def analyze_sentiment_texts(texts: List[str]) -> List[Dict[str,Any]]:
    out = hf_sentiment(texts)
    for r in out:
        r["numeric"] = sentiment_label_to_num(r["label"], r["score"])
    return out

def fake_review_heuristic(texts: List[str]) -> pd.DataFrame:
    if not texts:
        return pd.DataFrame(columns=["text","fake_score","fake_flag"])
    df = pd.DataFrame({"text": texts})
    df["word_count"] = df["text"].str.split().apply(len)
    df["unique_ratio"] = df["text"].apply(lambda s: len(set(s.split()))/max(1,len(s.split())))
    df["exclaims"] = df["text"].str.count("!")
    df["fake_score"] = 0.1 + (df["word_count"].apply(lambda x: 0.5 if x<=3 else 0.0)) + ((1-df["unique_ratio"])*0.4) + (df["exclaims"].clip(0,3)*0.05)
    df["fake_score"] = df["fake_score"].clip(0,1)
    df["fake_flag"] = df["fake_score"] > 0.6
    return df

# ---------- Main Orchestrator ----------
async def analyze_product_all_channels(input_text: str) -> Dict[str,Any]:
    print("Starting analysis for:", input_text)
    is_url = isinstance(input_text, str) and input_text.startswith(("http://", "https://"))
    website_texts, website_ratings = ([], [])
    if is_url:
        website_texts, website_ratings = await scrape_reviews_from_page(input_text)
        print(f"Website reviews scraped: {len(website_texts)}")

    # Get product name
    product_name = extract_product_name_from_url(input_text) if is_url else input_text

    # Fetch YouTube comments
    yt_comments = fetch_youtube_comments(product_name, max_comments=50)
    if yt_comments:
        print(f"YouTube comments fetched: {len(yt_comments)}")
    all_texts = website_texts + yt_comments

    # Sentiment analysis
    summaries = {"website": {"count": len(all_texts), "avg_numeric": 0, "pos":0, "neg":0, "neu":len(all_texts)}}
    pos_summary = ""
    neg_summary = ""
    if all_texts:
        sent = analyze_sentiment_texts(all_texts[:200])
        nums = [s["numeric"] for s in sent]
        avg_num = np.mean(nums) if nums else 0
        pos = sum(1 for n in nums if n>0.1)
        neg = sum(1 for n in nums if n<-0.1)
        neu = len(nums)-pos-neg
        summaries["website"] = {"count": len(nums), "avg_numeric": avg_num, "pos":pos, "neg":neg, "neu":neu, "raw":sent}

        # Extract positive/negative summaries from sample reviews
        pos_summary = "\n".join([all_texts[i] for i, s in enumerate(sent) if s["numeric"] > 0.1][:5])
        neg_summary = "\n".join([all_texts[i] for i, s in enumerate(sent) if s["numeric"] < -0.1][:5])

    fake_df = fake_review_heuristic(all_texts) if all_texts else pd.DataFrame(columns=["text","fake_score","fake_flag"])
    fake_rate = float(fake_df["fake_flag"].mean()) if not fake_df.empty else 0.0

    total_comments = len(all_texts)
    final_trust = float((summaries["website"]["avg_numeric"] + 1)/2 * 100)
    verdict = "✅ Trusted Product" if final_trust >= 70 else ("⚠️ Mixed / Be Careful" if final_trust > 40 else "❌ Low Trust / Risk")

    return {
        "product_name": product_name,
        "summaries": summaries,
        "final_trust": final_trust,
        "fake_rate": fake_rate,
        "verdict": verdict,
        "total_comments": total_comments,
        "sample_reviews": all_texts[:8] if all_texts else [],
        "charts": {},
        "pos_summary": pos_summary,
        "neg_summary": neg_summary
    }

# ---------- Run Analyzer as Script ----------
if __name__ == "__main__":
    test_input = input("Enter product URL or name: ").strip()
    result = asyncio.run(analyze_product_all_channels(test_input))

    print("\n--- Analysis Result ---")
    print("Product Name:", result["product_name"])
    print("Total Reviews:", result["total_comments"])
    print("Verdict:", result["verdict"])
    print("Fake Rate:", f"{result['fake_rate']*100:.2f}%")
    print("Sample Reviews:", result["sample_reviews"])
    
    
    # ---------- AI Honest Review ----------
    print("\n====== AI Honest Review ======")
    ai_review = f"AI Honest Review for {result['product_name']}:\n\n"

    final_trust = result["final_trust"]
    fake_rate = result["fake_rate"]
    pos_summary = result["pos_summary"]
    neg_summary = result["neg_summary"]

    # Buy recommendation
    if final_trust >= 60:
        ai_review += f"Overall, this product comes highly recommended for purchase. It demonstrates strong performance across analyzed metrics with a trust score of {final_trust:.2f}%.\n"
        buy_recommendation = "Yes, people should consider buying it."
    elif final_trust > 40:
        ai_review += f"This product has mixed reviews and a moderate trust score of {final_trust:.2f}%. It may suit some users but proceed with caution.\n"
        buy_recommendation = "It depends on your specific needs; research further before buying."
    else:
        ai_review += f"Based on the analysis, I would advise against purchasing this product due to its low trust score of {final_trust:.2f}% and concerning feedback.\n"
        buy_recommendation = "No, it's better to look for alternatives."

    ai_review += f"Buy Recommendation: {buy_recommendation}\n\n"

    # Strengths and Weaknesses
    ai_review += "Strengths (What most people say):\n"
    ai_review += f"{pos_summary}\n\n" if pos_summary else "Limited positive feedback available.\n\n"

    ai_review += "Weaknesses (What most people say):\n"
    ai_review += f"{neg_summary}\n\n" if neg_summary else "Limited negative feedback available.\n\n"

    # Brand Improvement Suggestions
    ai_review += "How the Brand Can Improve Reputation:\n"
    ai_review += "- Actively address negative customer reviews by responding promptly and resolving issues.\n"
    if fake_rate > 0.2:
        ai_review += "- Focus on genuine marketing to reduce reliance on potentially fake reviews.\n"
    ai_review += "- Enhance product quality based on common complaints from sentiments and emotions.\n"
    ai_review += "- Increase engagement on social platforms to build trust and gather more authentic feedback.\n"
    ai_review += "- Invest in customer service improvements to turn negative experiences into positive ones.\n"

    print(ai_review)