import os
import requests
from googleapiclient.discovery import build

URL = "https://www.googleapis.com/customsearch/v1"
SITE_URL = "https://customsearch.googleapis.com/customsearch/v1/siterestrict"
OTHER = "https://www.googleapis.com/youtube/v3/search"


def search(q):
    r = requests.get(URL, params={"key": os.environ["CSE_KEY"], "cx": os.environ["CSE_CX"], "q": q})
    data = r.json()
    return [i["link"] for i in data.get("items", [])], data["searchInformation"]["totalResults"]


def search_sdk(q):
    service = build("customsearch", "v1", developerKey=os.environ["CSE_KEY"])
    return service.cse().list(q=q, cx=os.environ["CSE_CX"]).execute()
