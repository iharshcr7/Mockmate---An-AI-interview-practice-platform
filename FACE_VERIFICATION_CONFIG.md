# Face Verification Configuration Guide

## Problem: Interview Getting Terminated Too Quickly

If your interview is being terminated due to face verification issues, you have several options to fix this:

## Quick Fix Options

### Option 1: Disable Face Termination Completely (Recommended for Testing)

Create a `.env` file in the project root:

```bash
FACE_VERIFICATION_ENABLED=false
```

This will disable automatic termination but still track face matching for monitoring.

### Option 2: Increase Termination Threshold (Recommended for Production)

Create a `.env` file:

```bash
FACE_VERIFICATION_ENABLED=true
FACE_TERMINATION_THRESHOLD=15
FACE_ALERT_THRESHOLD=8
```

This allows 15 consecutive mismatches before termination (vs default 10).

### Option 3: Make Face Matching More Lenient

Edit `app.py` around line 755:

```python
# Current (balanced)
matched = similarity >= 0.35  # DeepFace
matched = identity_score >= 0.58  # OpenCV

# More lenient (fewer false negatives)
matched = similarity >= 0.30  # DeepFace
matched = identity_score >= 0.50  # OpenCV
```

## Current Settings (After Fix)

### Face Matching Thresholds
- **DeepFace threshold**: 0.35 (was 0.45 - now more lenient)
- **OpenCV threshold**: 0.58 (was 0.68 - now more lenient)

### Termination Settings
- **Alert threshold**: 5 consecutive mismatches (shows warning)
- **Termination threshold**: 10 consecutive mismatches (ends interview)
- **Can be disabled**: Set `FACE_VERIFICATION_ENABLED=false`

## Configuration via Environment Variables

### Step 1: Create .env File

Copy the example:
```bash
cp .env.example .env
```

### Step 2: Edit Settings

Open `.env` and adjust:

```bash
# Disable termination completely
FACE_VERIFICATION_ENABLED=false

# OR keep it enabled but more lenient
FACE_VERIFICATION_ENABLED=true
FACE_TERMINATION_THRESHOLD=20  # Very lenient
FACE_ALERT_THRESHOLD=10
```

### Step 3: Restart Application

```bash
python app.py
```

## Recommended Settings by Use Case

### Development/Testing
```bash
FACE_VERIFICATION_ENABLED=false
```
No termination, focus on testing other features.

### Lenient Production (Recommended)
```bash
FACE_VERIFICATION_ENABLED=true
FACE_TERMINATION_THRESHOLD=15
FACE_ALERT_THRESHOLD=8
```
Allows temporary face occlusion, looking away, adjusting position.

### Balanced Production
```bash
FACE_VERIFICATION_ENABLED=true
FACE_TERMINATION_THRESHOLD=10
FACE_ALERT_THRESHOLD=5
```
Good balance between security and user experience.

### Strict Production
```bash
FACE_VERIFICATION_ENABLED=true
FACE_TERMINATION_THRESHOLD=5
FACE_ALERT_THRESHOLD=3
```
High security, but may have false positives.

## Understanding the Thresholds

### Face Matching Threshold
- **Range**: 0.0 to 1.0
- **Higher = Stricter**: Requires closer face match
- **Lower = More Lenient**: Accepts more variation

**Current**: 0.35 (DeepFace), 0.58 (OpenCV)

### Termination Threshold
- **Number of consecutive mismatches**
- **Higher = More Lenient**: Takes longer to terminate
- **Lower = Stricter**: Terminates faster

**Current**: 10 consecutive mismatches

### Alert Threshold
- **Number of consecutive mismatches before warning**
- **Should be less than termination threshold**

**Current**: 5 consecutive mismatches

## Troubleshooting

### Interview Still Terminating Too Fast

1. **Increase termination threshold**:
   ```bash
   FACE_TERMINATION_THRESHOLD=20
   ```

2. **Lower face matching threshold** in `app.py`:
   ```python
   matched = similarity >= 0.30  # Even more lenient
   ```

3. **Disable termination temporarily**:
   ```bash
   FACE_VERIFICATION_ENABLED=false
   ```

### Face Verification Not Working at All

1. Check if face was registered during signup
2. Verify `face_data/` folder exists
3. Check camera permissions
4. Look at console logs for errors

### Getting Too Many False Positives (Wrong Person Passing)

1. **Increase face matching threshold** in `app.py`:
   ```python
   matched = similarity >= 0.40  # Stricter
   ```

2. **Decrease termination threshold**:
   ```bash
   FACE_TERMINATION_THRESHOLD=5
   ```

## Testing Face Verification

### Test 1: Normal Interview
1. Start interview
2. Look at camera normally
3. Should not get any warnings

### Test 2: Temporary Occlusion
1. Start interview
2. Look away for 2-3 seconds
3. Look back at camera
4. Mismatch streak should reset to 0

### Test 3: Extended Occlusion
1. Start interview
2. Cover face or look away
3. After 5 mismatches: Should see warning
4. After 10 mismatches: Should terminate (if enabled)

## Monitoring Face Verification

Check the console logs during interview:

```
Detected 1 face(s), happy score: 0.234
  Face 1: happy=0.23, neutral=0.65
Identity: matched=True, score=0.72, streak=0
```

If you see:
- `matched=False` frequently: Thresholds too strict
- `streak` increasing: Face not matching
- `streak` resetting: Face matching working correctly

## Advanced Configuration

### Adjust Thresholds in Code

Edit `app.py` around line 755:

```python
# DeepFace threshold
matched = similarity >= 0.35  # Adjust this (0.0-1.0)

# OpenCV fallback threshold  
matched = identity_score >= 0.58  # Adjust this (0.0-1.0)
```

### Adjust Termination Logic

Edit `app.py` around line 768:

```python
# Use configurable thresholds
should_terminate = FACE_VERIFICATION_ENABLED and mismatch_streak >= FACE_TERMINATION_THRESHOLD
show_alert = mismatch_streak >= FACE_ALERT_THRESHOLD
```

## Best Practices

1. **Start Lenient**: Begin with high thresholds, adjust down if needed
2. **Test Thoroughly**: Test with different lighting, angles, distances
3. **Monitor Logs**: Watch console output during interviews
4. **User Feedback**: Ask users if they're getting false terminations
5. **Gradual Adjustment**: Make small changes, test, repeat

## Summary of Changes Made

### Before (Too Strict)
- DeepFace threshold: 0.45
- OpenCV threshold: 0.68
- Termination: 5 mismatches
- Result: Too many false terminations

### After (Balanced)
- DeepFace threshold: 0.35 ✓
- OpenCV threshold: 0.58 ✓
- Termination: 10 mismatches ✓
- Configurable via .env ✓
- Can be disabled ✓
- Result: Better user experience

## Quick Commands

### Disable Face Termination
```bash
echo "FACE_VERIFICATION_ENABLED=false" > .env
python app.py
```

### Make Very Lenient
```bash
cat > .env << EOF
FACE_VERIFICATION_ENABLED=true
FACE_TERMINATION_THRESHOLD=20
FACE_ALERT_THRESHOLD=10
EOF
python app.py
```

### Reset to Defaults
```bash
rm .env
python app.py
```

## Support

If you're still having issues:
1. Check `.env` file exists and is loaded
2. Verify thresholds in console logs
3. Test with good lighting and camera angle
4. Consider disabling termination for now
5. Adjust thresholds gradually

The system is now much more lenient and should work better for legitimate users!
