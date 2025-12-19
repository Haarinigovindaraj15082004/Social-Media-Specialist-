import os
from dotenv import load_dotenv
load_dotenv()

from app.services.instagram import post_image, list_media

def main():
    print("Posting a test image...")
    res = post_image(
        image_url="https://images.pexels.com/photos/414612/pexels-photo-414612.jpeg?auto=compress&cs=tinysrgb&w=1080&h=1080&fit=crop",
        caption="Testing Soshie Agent✌🏻💛💚",
    )
    print("Publish result:", res)

    print("\nLatest media:")
    print(list_media(3))

if __name__ == "__main__":
    main()
