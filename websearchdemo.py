"""Web Search and Link Analysis Demonstration.
The miniature website is fictional. Fetching is simulated locally: no internet
requests are made. Crawl and index the pages BEFORE asking for a search query.
"""
from collections import Counter, defaultdict, deque
from html.parser import HTMLParser
from urllib.parse import urljoin, urldefrag, urlsplit
from urllib.robotparser import RobotFileParser
from math import log, sqrt
import re

BASE = "https://campus.example/"

# A miniature web collection: HTML pages connected by real HTML hyperlinks.
# Relative links are resolved to absolute URLs by the crawler.
PAGES = {
    "/": """<title>University learning portal</title>
        <h1>Academic resources</h1><p>Find guides, research and campus news.</p>
        <a href='/guide'>AI in higher education guide</a>
        <a href='/research'>Research on AI in higher education</a>
        <a href='/directory'>Research resources</a>
        <a href='/news'>Campus news</a>
        <a href='/private'>Staff records</a>""",
    "/guide": """<title>AI in higher education: a guide</title>
        <p>Artificial intelligence supports teaching and learning in higher education.
        This guide discusses responsible AI use, assessment and student learning.</p>
        <a href='/research'>AI education research</a>
        <a href='/directory'>Academic resources</a>""",
    "/research": """<title>Research on AI in higher education</title>
        <p>Research examines generative AI in higher education, student learning,
        independent reasoning and assessment. The study discusses academic evidence.</p>
        <a href='/guide'>Responsible AI guide</a>""",
    "/directory": """<title>Academic resource directory</title>
        <p>A directory of university research and learning resources.</p>
        <a href='/guide'>AI in higher education guide</a>
        <a href='/research'>Generative AI research</a>
        <a href='/news'>Latest campus news</a>
        <a href='/research#abstract'>Research abstract</a>
        <a href='/copy'>Mirror of campus news</a>
        <a href='/missing'>Archived announcement</a>""",
    "/news": """<title>Campus news and events</title>
        <p>A campus workshop introduces digital tools and artificial intelligence.
        Students attend a technology exhibition and sports day.</p>
        <a href='/guide'>AI teaching guide</a>""",
    "/private": "<title>Staff records</title><p>Not available for crawling.</p>",
}
PAGES["/copy"] = PAGES["/news"]  # Intentional duplicate content.
ROBOTS = "User-agent: *\nDisallow: /private\n"
STOP_WORDS = {"a", "an", "the", "in", "of", "and", "to", "for", "on", "is"}


def tokenize(text):
    return [w for w in re.findall(r"\b\w+\b", text.lower()) if w not in STOP_WORDS]


class PageParser(HTMLParser):
    """Extract title, visible text and hyperlinks with their anchor text."""
    def __init__(self):
        super().__init__()
        self.title = ""
        self.body = []
        self.links = []
        self.in_title = False
        self.href = None
        self.anchor = []
        self.hidden = False

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self.in_title = True
        elif tag in ("script", "style"):
            self.hidden = True
        elif tag == "a":
            self.href = dict(attrs).get("href")
            self.anchor = []

    def handle_data(self, data):
        if self.hidden:
            return
        if self.in_title:
            self.title += data
        else:
            self.body.append(data.strip())
        if self.href is not None:
            self.anchor.append(data.strip())

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        elif tag in ("script", "style"):
            self.hidden = False
        elif tag == "a" and self.href is not None:
            self.links.append((self.href, " ".join(self.anchor)))
            self.href = None


def crawl(seed):
    """Breadth-first crawling with a URL frontier and duplicate checks."""
    print("\n1. WEB CRAWLING")
    robots = RobotFileParser()
    robots.parse(ROBOTS.splitlines())
    frontier = deque([seed])
    seen = {seed}                 # URLs already queued: avoid repeated visits.
    documents, content_seen, aliases = {}, {}, {}
    while frontier:
        url = frontier.popleft()
        if not robots.can_fetch("TeachingCrawler", url):
            print("BLOCKED by robots.txt:", url)
            continue
        # Simulated page fetch: replace with HTTP fetching in a real crawler.
        html = PAGES.get(urlsplit(url).path)
        if html is None:
            print("NOT FOUND:", url)
            continue
        if html in content_seen:
            aliases[url] = content_seen[html]
            print("DUPLICATE CONTENT:", url, "->", aliases[url])
            continue
        content_seen[html] = url
        parser = PageParser()
        parser.feed(html)
        links = []
        for href, anchor in parser.links:
            target = urldefrag(urljoin(url, href))[0]
            if urlsplit(target).netloc != urlsplit(BASE).netloc:
                continue  # Keep the demonstration inside its miniature site.
            links.append((target, anchor))
            if target not in seen:
                seen.add(target)
                frontier.append(target)
        documents[url] = {"title": parser.title.strip(),
                          "text": " ".join(x for x in parser.body if x),
                          "links": links}
        print("CRAWLED:", url, "| URLs waiting:", len(frontier))
    return documents, aliases


def build_index(documents, aliases):
    """Build a directed link graph and inverted index, including anchor text."""
    print("\n2. INDEXING AND LINK GRAPH")
    graph = {url: set() for url in documents}
    incoming_anchors = defaultdict(list)
    for url, page in documents.items():
        for target, anchor in page["links"]:
            target = aliases.get(target, target)
            if target in documents and target != url:
                graph[url].add(target)
                incoming_anchors[target].append(anchor)
    index = defaultdict(dict)
    for url, page in documents.items():
        # Title, page text, and descriptions supplied by incoming hyperlinks.
        words = tokenize(page["title"] + " " + page["text"] + " " +
                         " ".join(incoming_anchors[url]))
        for term, count in Counter(words).items():
            index[term][url] = count
        print(url, "->", ", ".join(sorted(graph[url])) or "(no outlinks)")
    print("Indexed pages:", len(documents), "| Unique terms:", len(index))
    print("Example postings for 'research':", dict(index.get("research", {})))
    return index, graph


def pagerank(graph, damping=0.85, iterations=100):
    """Random-surfer PageRank, with uniform redistribution at dangling nodes."""
    n = len(graph)
    scores = {url: 1 / n for url in graph}
    for _ in range(iterations):
        dangling = sum(scores[u] for u in graph if not graph[u]) / n
        updated = {u: (1 - damping) / n + damping * dangling for u in graph}
        for source, targets in graph.items():
            for target in targets:
                updated[target] += damping * scores[source] / len(targets)
        scores = updated
    return scores


def normalize(scores):
    length = sqrt(sum(value ** 2 for value in scores.values()))
    return {u: v / length if length else 0 for u, v in scores.items()}


def hits(graph, iterations=30):
    """HITS on the miniature graph: separate authority and hub scores."""
    hubs = {u: 1.0 for u in graph}
    for _ in range(iterations):
        authorities = {u: sum(hubs[v] for v in graph if u in graph[v])
                       for u in graph}
        authorities = normalize(authorities)
        hubs = normalize({u: sum(authorities[v] for v in graph[u]) for u in graph})
    return hubs, authorities


def search(query, documents, index, importance):
    """Retrieve candidates and combine cosine TF-IDF with global PageRank."""
    query_tf = Counter(tokenize(query))
    candidates = set().union(*(set(index.get(w, {})) for w in query_tf))
    if not candidates:
        print("No matching pages.")
        return
    n = len(documents)
    # Smoothed IDF; cosine similarity lies in [0, 1] for nonnegative vectors.
    idf = {w: log((n + 1) / (len(postings) + 1)) + 1
           for w, postings in index.items()}
    q = {w: tf * idf.get(w, log(n + 1) + 1) for w, tf in query_tf.items()}
    q_norm = sqrt(sum(v*v for v in q.values()))
    results = []
    for url in candidates:
        vector = {w: postings[url] * idf[w] for w, postings in index.items()
                  if url in postings}
        dot = sum(q[w] * vector.get(w, 0) for w in q)
        norm = sqrt(sum(v*v for v in vector.values()))
        relevance = dot / (q_norm * norm) if q_norm and norm else 0
        authority = importance[url] / max(importance.values())
        # Illustrative weights, not the scoring formula of a real search engine.
        final = 0.8 * relevance + 0.2 * authority
        results.append((url, relevance, authority, final))
    print("\n4. TEXT-ONLY RANKING (TF-IDF cosine similarity)")
    for i, row in enumerate(sorted(results, key=lambda r: (-r[1], r[0])), 1):
        print(f"{i}. {documents[row[0]]['title']}  |  relevance={row[1]:.3f}")
    print("\n5. SEARCH RESULTS (80% relevance + 20% normalized PageRank)")
    for i, (url, rel, auth, score) in enumerate(
            sorted(results, key=lambda r: (-r[3], r[0])), 1):
        page = documents[url]
        print(f"\n{i}. {page['title']}")
        print("   URL:", url)
        print("   Snippet:", page["text"][:125] + ("..." if len(page["text"]) > 125 else ""))
        print(f"   Relevance={rel:.3f} | Link score={auth:.3f} | Final={score:.3f}")


def main():
    print("A MINI WEB SEARCH ENGINE")
    print("Fictional HTML pages; offline simulation, not a live web search.")
    documents, aliases = crawl(BASE)
    index, graph = build_index(documents, aliases)
    importance = pagerank(graph)
    hubs, authorities = hits(graph)
    print("\n3. LINK ANALYSIS: PAGERANK AND HITS")
    print(f"{'Page':36} {'PageRank':>9} {'Hub':>9} {'Authority':>10}")
    for url in sorted(graph, key=lambda u: (-importance[u], u)):
        print(f"{url:36} {importance[url]:9.4f} {hubs[url]:9.4f} {authorities[url]:10.4f}")
    print(f"PageRank sum: {sum(importance.values()):.6f}")
    print("\nTry: AI in higher education | research | campus news | sports")
    while True:
        try:
            query = input("\nSearch query (Enter = AI in higher education; quit = exit): ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if query.lower() == "quit":
            break
        search(query or "AI in higher education", documents, index, importance)


if __name__ == "__main__":
    main()
