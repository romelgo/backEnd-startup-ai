"""
Script to test and fix clip URLs in Firestore
"""

import firebase_admin
from firebase_admin import credentials, firestore, storage
from pathlib import Path

# Initialize Firebase
cred_path = Path("firebase-credentials.json")
if not cred_path.exists():
    print("❌ Firebase credentials not found!")
    exit(1)

cred = credentials.Certificate(str(cred_path))
firebase_admin.initialize_app(cred, {
    'storageBucket': 'view-ai-45c08.firebasestorage.app'
})

db = firestore.client()
bucket = storage.bucket()

def fix_clip_urls():
    """Fix all clip URLs in Firestore"""
    print("🔍 Fetching clips from Firestore...")
    
    clips_ref = db.collection('clips')
    clips = clips_ref.stream()
    
    updated_count = 0
    error_count = 0
    
    for clip_doc in clips:
        clip_data = clip_doc.to_dict()
        clip_id = clip_doc.id
        
        # Get storage path
        storage_path = clip_data.get('storage_path') or clip_data.get('filename')
        
        if not storage_path:
            print(f"⚠️  Clip {clip_id} has no storage_path or filename")
            error_count += 1
            continue
        
        # Generate correct URL
        bucket_name = bucket.name
        encoded_path = storage_path.replace('/', '%2F')
        correct_url = f"https://firebasestorage.googleapis.com/v0/b/{bucket_name}/o/{encoded_path}?alt=media"
        
        current_url = clip_data.get('download_url', '')
        
        if current_url != correct_url:
            print(f"📝 Updating clip {clip_id}")
            print(f"   Old URL: {current_url}")
            print(f"   New URL: {correct_url}")
            
            try:
                # Update Firestore
                clips_ref.document(clip_id).update({
                    'download_url': correct_url
                })
                updated_count += 1
                print(f"   ✅ Updated!")
            except Exception as e:
                print(f"   ❌ Error: {e}")
                error_count += 1
        else:
            print(f"✓ Clip {clip_id} already has correct URL")
    
    print(f"\n📊 Summary:")
    print(f"   ✅ Updated: {updated_count}")
    print(f"   ❌ Errors: {error_count}")

def test_storage_access():
    """Test if we can access files in Storage"""
    print("\n🧪 Testing Storage access...")
    
    try:
        # List files in clips folder
        blobs = bucket.list_blobs(prefix='clips/', max_results=5)
        
        print("📁 Files found in Storage:")
        for blob in blobs:
            print(f"   - {blob.name}")
            
            # Check if blob is public
            try:
                blob.reload()
                print(f"     Content-Type: {blob.content_type}")
                print(f"     Public: {blob.public_url is not None}")
                
                # Generate correct URL
                encoded_path = blob.name.replace('/', '%2F')
                correct_url = f"https://firebasestorage.googleapis.com/v0/b/{bucket.name}/o/{encoded_path}?alt=media"
                print(f"     URL: {correct_url}")
                
            except Exception as e:
                print(f"     ⚠️  Error checking blob: {e}")
        
    except Exception as e:
        print(f"❌ Error listing blobs: {e}")

if __name__ == "__main__":
    print("🔧 Firebase Clip URL Fixer\n")
    
    # Test storage access first
    test_storage_access()
    
    # Ask user if they want to fix URLs
    print("\n" + "="*50)
    response = input("\n¿Quieres actualizar las URLs de los clips en Firestore? (s/n): ")
    
    if response.lower() == 's':
        fix_clip_urls()
    else:
        print("❌ Operación cancelada")
