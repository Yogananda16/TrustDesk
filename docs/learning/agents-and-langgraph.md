# Agents and LangGraph

**What:** an *agent* is a program where a model chooses the next step, such as which tool to call. *LangGraph* describes that program as a graph: named steps (nodes), the arrows between them (edges), and a shared state each step reads and updates.

**Why here:** the assistant has to choose between searching the documents and looking up records, then pick a tool. A graph makes those choices visible, testable one at a time, and limited to the paths drawn.

**How it works:** the router asks the model for a route as JSON. For a record question, the picker is shown only the caller's allowed tools and returns a tool name and arguments; the tool runs through the same permission check, row-level security and audit log as before; the writer must cite the result. Anything unexpected ends in a fixed "I can't help".

**Surprise:** the agent adds no new security rule of its own. It is safe because it has no way into the data except the tool runner, so the worst a confused or manipulated model can do is make a lookup the caller was already allowed to make.
