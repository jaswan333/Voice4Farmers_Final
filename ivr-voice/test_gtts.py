import os
import sys
from gtts import gTTS
from main import _translate

def test_gtts():
    print("Testing Translation & gTTS Integration...")
    
    try:
        # Test 1: English to Tamil
        english_text = "Rice farming requires proper irrigation and nitrogen management."
        print(f"Original text: {english_text}")
        
        tamil_text = _translate(english_text, 'en', 'ta')
        print(f"Tamil translation successful (length: {len(tamil_text)} chars)")
        
        # Test 2: Tamil to English (farmer speech simulation)
        farmer_speech = "தக்காளி செடியயின் இலைகள் மஞ்சளாகி விட்டது"
        translated_to_en = _translate(farmer_speech, 'ta', 'en')
        print(f"Farmer speech translation (TA->EN): '{translated_to_en}'")
        
        # Test 3: Generate Tamil Audio via gTTS
        print("Generating Tamil audio with gTTS...")
        tts = gTTS(text=tamil_text, lang='ta')
        os.makedirs("test_audio", exist_ok=True)
        test_file = os.path.join("test_audio", "gtts_tamil_test.mp3")
        tts.save(test_file)
        
        print(f"Audio generated successfully: {test_file}")
        print(f"File size: {os.path.getsize(test_file)} bytes")
        
        # Test 4: English to Hindi
        hindi_text = _translate(english_text, 'en', 'hi')
        print(f"Hindi translation successful (length: {len(hindi_text)} chars)")

        return True
        
    except Exception as e:
        print(f"Test failed: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = test_gtts()
    if success:
        print("\nAll translation and gTTS tests PASSED!")
        print("Ready for deployment.")
    else:
        print("\nIntegration tests failed!")
        sys.exit(1)