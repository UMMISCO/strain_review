"""
It queries the OpenAlex API to retrieve a list of papers matching:
    - methods: for the methodological review section
"""

import requests
from pathlib import Path
import json
from datetime import datetime
import pandas as pd

# endpoint
OPENALEX_ENDPOINT = "https://api.openalex.org/works"

# loading OpenAlex API key from secret.txt
secret_file = Path(__file__).parent / "secret.txt"
with open(secret_file) as f:
    for line in f:
        if line.startswith("OPENALEX_API="):
            OPENALEX_API = line.split("=", 1)[1].strip()
            break

# Load query from query_openalex.txt
query_file = Path(__file__).parent / "query_openalex.txt"
with open(query_file) as f:
    # Read the entire file and clean up whitespace/newlines
    query = " ".join(f.read().split())


def fetch_papers(query, search_field, per_page=100, page=1, work_types=None):
    """
    Fetch papers from OpenAlex matching the query in a specific field.
    
    Args:
        query (str): Search query string
        search_field (str): Field to search in ('title.search' or 'abstract.search')
        per_page (int): Number of results per page (max 100)
        page (int): Page number for pagination
        work_types (list): List of work types to include (e.g., ['article', 'preprint'])
                          If None, includes only articles and book chapters
    
    Returns:
        dict: JSON response from OpenAlex API
    """
    if work_types is None:
        work_types = ['article'] # more types can be added, for example: ['article', 'book-chapter', 'preprint']
    
    # Build type filter using | for boolean OR within a single filter attribute
    type_filter = 'type:' + '|'.join(work_types)

    params = {
        "filter": f"{search_field}:{query},{type_filter}",
        "per_page": per_page,
        "page": page,
        "api_key": OPENALEX_API
    }
    
    response = requests.get(OPENALEX_ENDPOINT, params=params)
    
    # Print the complete request URL
    full_url = response.request.url
    print(f"Complete request URL:\n{full_url}\n")
    
    response.raise_for_status()  # Raise exception for HTTP errors
    
    return response.json()


def fetch_all_pages(query, search_field):
    """Fetch all pages for a given query and search field, return list of results."""
    first_page = fetch_papers(query, search_field, page=1)
    total_papers = first_page['meta']['count']
    per_page = first_page['meta']['per_page']
    total_pages = -(-total_papers // per_page)

    print(f"  [{search_field}] Found {total_papers} papers across {total_pages} pages")

    results = first_page['results']
    for page in range(2, total_pages + 1):
        print(f"  [{search_field}] Fetching page {page}/{total_pages}...")
        results.extend(fetch_papers(query, search_field, page=page)['results'])

    return results


# Test the request
if __name__ == "__main__":
    try:
        # Fetch from title and abstract separately, then deduplicate
        print("Searching in titles...")
        title_results = fetch_all_pages(query, 'title.search')

        print("\nSearching in abstracts...")
        abstract_results = fetch_all_pages(query, 'abstract.search')

        # Deduplicate by OpenAlex ID
        seen = {}
        for paper in title_results + abstract_results:
            seen[paper['id']] = paper
        all_results = list(seen.values())

        print(f"\nRetrieved {len(all_results)} unique papers total "
              f"({len(title_results)} from title, {len(abstract_results)} from abstract)")

        # Save full results as JSON
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        results_dir = Path(__file__).parent / "results"
        results_dir.mkdir(exist_ok=True)

        json_file = results_dir / f"openalex_results_{timestamp}.json"
        with open(json_file, 'w') as f:
            json.dump({"meta": {"count": len(all_results)}, "results": all_results}, f, indent=2)
        print(f"\nFull results saved to: {json_file}")

        # Save summary as CSV for easy review
        rows = []
        for paper in all_results:
            title = paper.get('title', 'N/A')
            year = paper.get('publication_year', 'N/A')
            doi = paper.get('doi', 'N/A')
            paper_id = paper.get('id', 'N/A')

            # Extract authors
            authors = ', '.join([auth['author']['display_name'] for auth in paper.get('authorships', [])[:3]])
            if len(paper.get('authorships', [])) > 3:
                authors += ' et al.'

            # Extract publication name
            pub_name = 'N/A'
            if paper.get('primary_location', {}).get('source'):
                pub_name = paper['primary_location']['source'].get('display_name', 'N/A')

            rows.append({'Title': title, 'Authors': authors, 'Year': year,
                         'Publication': pub_name, 'DOI': doi, 'OpenAlex ID': paper_id})

        csv_file = results_dir / f"openalex_summary_{timestamp}.csv"
        pd.DataFrame(rows).to_csv(csv_file, index=False)
        print(f"Summary saved to: {csv_file}")

    except Exception as e:
        print(f"Error: {e}")