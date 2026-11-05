import os
import tempfile

os.environ["STUDIO_DB"] = os.path.join(tempfile.mkdtemp(prefix="studio-test-"), "test.db")
os.environ["STUDIO_LLM_BASE_URL"] = ""
os.environ["STUDIO_LLM_API_KEY"] = ""
os.environ["STUDIO_RESEARCH_API_KEY"] = ""
