import requests
import json
import time
import os
import sys

# --- Configuration ---
# You must have an M2M API token from https://ers.cr.usgs.gov/
# Generate an application token from your account settings (Machine-to-Machine (M2M) API)
# Note: The environment variable is named 'password' but should contain your APPLICATION TOKEN, not your password
USERNAME = os.environ.get("usgs_earthexplorer_username")
M2M_TOKEN = os.environ.get("usgs_earthexplorer_password")

# GMTED2010 Dataset name in EarthExplorer M2M
DATASET_NAME = "gmted2010"
# USGS M2M API endpoint (stable version)
API_URL = "https://m2m.cr.usgs.gov/api/api/json/stable/"

# send http request
def sendRequest(url, data, apiKey=None):
    """Send request to USGS M2M API following their standard pattern."""
    pos = url.rfind('/') + 1
    endpoint = url[pos:]

    if apiKey == None:
        headers = {'Content-Type': 'application/json'}
    else:
        headers = {'X-Auth-Token': apiKey, 'Content-Type': 'application/json'}

    if data is not None:
        json_data = json.dumps(data)
    else:
        json_data = None

    response = requests.post(url, json_data, headers=headers)

    try:
        httpStatusCode = response.status_code
        if response == None:
            print("No output from service")
            return None
        output = json.loads(response.text)
        if output['errorCode'] != None:
            print("Failed Request ID", output.get('requestId', 'N/A'))
            print(output['errorCode'], "-", output['errorMessage'])
            return None
        if httpStatusCode == 404:
            print("404 Not Found")
            return None
        elif httpStatusCode == 401:
            print("401 Unauthorized")
            return None
        elif httpStatusCode == 400:
            print("Error Code", httpStatusCode)
            return None
    except Exception as e:
        response.close()
        pos = API_URL.find('api')
        print(f"Failed to parse request {endpoint} response. Re-check the input {json_data}. The input examples can be found at {url[:pos]}api/docs/reference/#{endpoint}\n")
        print(f"Exception: {e}")
        return None
    response.close()
    print(f"Finished request {endpoint} with request ID {output['requestId']}\n")

    return output['data']

def download_gmted_data():
    # 1. Login with M2M API Token to get session token
    if not USERNAME or not M2M_TOKEN:
        print("Credentials not found. Set 'usgs_earthexplorer_username' and 'usgs_earthexplorer_password' environment variables.")
        print("Note: 'usgs_earthexplorer_password' should contain your APPLICATION TOKEN (not your actual password)")
        return

    print("Logging in with M2M API token...")
    # Use login-token endpoint with username and token
    login_data = {'username': USERNAME, 'token': M2M_TOKEN}
    api_key = sendRequest(API_URL + "login-token", login_data)

    if not api_key:
        print("Login failed. Check your credentials.")
        return

    print("API Key: " + api_key + "\n")
    print("Login successful, obtained session token.")

    try:
        # 2. Search for GMTED2010 files with Spatial Filter (> 60N)
        # We define a bounding box covering all longitudes from 60N to 90N
        spatial_filter = {
            "filterType": "mbr",
            "lowerLeft": {"latitude": 60, "longitude": -180},
            "upperRight": {"latitude": 90, "longitude": 180}
        }

        search_params = {
            "datasetName": DATASET_NAME,
            "maxResults": 50,  # Increased to capture more northern tiles
            "sceneFilter": {
                "spatialFilter": spatial_filter
            }
        }

        print(f"Searching for {DATASET_NAME} scenes above 60N...")
        search_results = sendRequest(API_URL + "scene-search", search_params, api_key)

        if not search_results or 'results' not in search_results:
            print("No scenes found.")
            return

        scenes = search_results['results']
        entity_ids = [scene['entityId'] for scene in scenes]
        print(f"Found {len(entity_ids)} scenes above 60N.")

        if not entity_ids:
            print("No entity IDs found.")
            return

        # 3. Request Download URLs
        download_params = {
            "datasetName": DATASET_NAME,
            "entityIds": entity_ids
        }

        print("Requesting download URLs...")
        download_options = sendRequest(API_URL + "download-options", download_params, api_key)

        if not download_options:
            print("Could not retrieve download options.")
            return

        download_list = []
        for option in download_options:
            if option['available']:
                download_list.append({'entityId': option['entityId'], 'productId': option['id']})

        print(f"Found {len(download_list)} available downloads.")

        # 4. Final Download Execution
        if download_list:
            request_params = {"downloads": download_list}
            request_results = sendRequest(API_URL + "download-request", request_params, api_key)

            if not request_results:
                print("Download request failed.")
                return

            # Check for immediate downloads
            if 'availableDownloads' in request_results and request_results['availableDownloads']:
                for download in request_results['availableDownloads']:
                    url = download['url']
                    filename = os.path.basename(url.split('?')[0])
                    print(f"Downloading {filename}...")

                    r = requests.get(url, stream=True)
                    with open(filename, 'wb') as f:
                        for chunk in r.iter_content(chunk_size=8192):
                            f.write(chunk)
                    print(f"Finished downloading {filename}")

            # Note: Some orders may go to 'preparingDownloads' (asynchronous)
            if 'preparingDownloads' in request_results and request_results['preparingDownloads']:
                print(f"{len(request_results['preparingDownloads'])} files are being prepared by USGS. You will need to check back later via the 'download-retrieve' endpoint.")
        else:
            print("No downloads available.")

    except Exception as e:
        print(f"An error occurred during download: {e}")
        import traceback
        traceback.print_exc()
    finally:
        # Logout to end the session
        print("Logging out...")
        if sendRequest(API_URL + "logout", None, api_key) == None:
            print("Logged Out\n")
        else:
            print("Logout Failed\n")

if __name__ == "__main__":
    download_gmted_data()
