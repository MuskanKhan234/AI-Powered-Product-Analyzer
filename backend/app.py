from http.client import HTTPException
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from analyzer import analyze_product_all_channels as analyze_product

app = FastAPI()

# CORS setup
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Adjust for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Custom StaticFiles for SPA routing
class SPAStaticFiles(StaticFiles):
    async def get_response(self, path: str, scope):
        try:
            return await super().get_response(path, scope)
        except (HTTPException, StarletteHTTPException) as ex:
            if ex.status_code == 404:
                return await super().get_response("index.html", scope)
            else:
                raise ex

# Mount the React build as SPA
app.mount("/", SPAStaticFiles(directory="../frontend/build", html=True), name="spa")

# Main API route for product analysis (async)
@app.post("/analyze")
async def analyze(request: Request):
    data = await request.json()
    product_url = data.get("url")

    if not product_url:
        return JSONResponse({"error": "No URL provided"}, status_code=400)

    try:
        # Call the analyzer function (sync for now)
        result = analyze_product(product_url)
        return result
    except Exception as e:
        print("❌ Error in analysis:", str(e))
        return JSONResponse({"error": str(e)}, status_code=500)

# Run with uvicorn
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)