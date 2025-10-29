import React, { useState } from "react";
import "./App.css";

function App() {
  const [url, setUrl] = useState("");
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);

  const handleAnalyze = async () => {
    if (!url) return alert("Please enter a product URL");

    setLoading(true);
    setResult(null);

    try {
      const response = await fetch("http://127.0.0.1:8000/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url }),
      });

      const data = await response.json();
      setResult(data);
    } catch (error) {
      console.error("Error:", error);
      alert("Failed to analyze product.");
    }

    setLoading(false);
  };

  return (
    <div className="container">
      <h1>🧠 AI Product Analyzer</h1>

      <input
        type="text"
        value={url}
        onChange={(e) => setUrl(e.target.value)}
        placeholder="Enter Product URL..."
      />
      <button onClick={handleAnalyze}>Analyze</button>

      {loading && <p>⏳ Analyzing...</p>}

      {result && (
        <div className="result-box">
          <h2>📦 Product Name:</h2>
          <p>{result.product_name}</p>

          <h2>🧾 Verdict:</h2>
          <p>{result.verdict}</p>

          <h2>📝 Fake Review Rate:</h2>
          <p>{(result.fake_rate * 100).toFixed(2)}%</p>

          <h2>📑 Sample Reviews:</h2>
          <ul>
            {result.sample_reviews && result.sample_reviews.length > 0 ? (
              result.sample_reviews.map((r, idx) => <li key={idx}>{r}</li>)
            ) : (
              <p>No reviews found.</p>
            )}
          </ul>

          {result.pos_summary && (
            <>
              <h2>👍 Positive Summary:</h2>
              <p>{result.pos_summary}</p>
            </>
          )}

          {result.neg_summary && (
            <>
              <h2>👎 Negative Summary:</h2>
              <p>{result.neg_summary}</p>
            </>
          )}

          {result.ai_review && (
            <>
              <h2>🤖 AI Honest Review:</h2>
              <pre style={{ whiteSpace: "pre-wrap" }}>{result.ai_review}</pre>
            </>
          )}

          {result.visualization && (
            <>
              <h2>📊 Visualization:</h2>
              <img
                src={`data:image/png;base64,${result.visualization}`}
                alt="Sentiment Analysis Chart"
                style={{ width: "70%", marginTop: "20px" }}
              />
            </>
          )}
        </div>
      )}
    </div>
  );
}

export default App;