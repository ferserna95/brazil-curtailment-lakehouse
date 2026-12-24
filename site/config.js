// Address of the public API. On this computer, scripts/serve.py answers instead.
window.API_URL = ["localhost", "127.0.0.1"].includes(location.hostname)
  ? ""
  : "https://1r14egdn24.execute-api.us-east-1.amazonaws.com";
