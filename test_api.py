#!/usr/bin/env python
import urllib.request
import json

BASE_URL = 'http://127.0.0.1:8000'

def test_api():
    # Test API root
    try:
        with urllib.request.urlopen(f'{BASE_URL}/api/') as response:
            print(f"API Root Status: {response.status}")
            if response.status == 200:
                data = json.loads(response.read().decode())
                print("API endpoints available:")
                for endpoint in data:
                    print(f"  - {endpoint}")
            else:
                print(f"Error: {response.read().decode()}")
    except Exception as e:
        print(f"API Root error: {e}")

    # Test announcements endpoint (should be public)
    try:
        with urllib.request.urlopen(f'{BASE_URL}/api/announcements/') as response:
            print(f"\nAnnouncements API Status: {response.status}")
            if response.status == 200:
                data = json.loads(response.read().decode())
                print(f"Found {len(data)} announcements")
                if data:
                    print(f"Sample announcement: {data[0].get('title', 'No title')}")
            else:
                print(f"Error: {response.read().decode()}")
    except Exception as e:
        print(f"Announcements API error: {e}")

if __name__ == '__main__':
    test_api()