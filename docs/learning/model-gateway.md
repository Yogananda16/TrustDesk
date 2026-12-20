# Model gateway

**What:** one function every model call passes through.

**Why here:** a model API is a slow, paid, sometimes-failing network call. Handling that once, in one place, is safer than trusting every caller to get it right.

**How it works:** it picks the provider from config, retries only failures that can fix themselves (waiting a little longer each time, which is *exponential backoff*), refuses a call if it could pass the run's spend cap, and logs numbers (tokens, cost, time) but never the text.

**Surprise:** the spend cap has to be checked *before* the call. After the call, the money is already gone.
