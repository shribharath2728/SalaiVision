export const PHONE_CAMERA_PRESETS = [
  { id: 'generic_smartphone', label: 'Generic Smartphone (Default)', hfovDeg: 69.0, eqFocalMm: 26 },
  { id: 'iphone_16_15_pro', label: 'Apple iPhone 16 / 15 Pro', hfovDeg: 73.7, eqFocalMm: 24 },
  { id: 'iphone_15_14_13', label: 'Apple iPhone 15 / 14 / 13', hfovDeg: 69.4, eqFocalMm: 26 },
  { id: 'samsung_s24_s23_s22', label: 'Samsung Galaxy S24 / S23 / S22', hfovDeg: 74.0, eqFocalMm: 23 },
  { id: 'samsung_a55_a54_a34', label: 'Samsung Galaxy A55 / A54 / A34', hfovDeg: 71.0, eqFocalMm: 25 },
  { id: 'google_pixel_8_7_6', label: 'Google Pixel 8 / 7 / 6', hfovDeg: 72.0, eqFocalMm: 24 },
  { id: 'oneplus_12_11_nord', label: 'OnePlus 12 / 11 / Nord Series', hfovDeg: 73.0, eqFocalMm: 24 },
  { id: 'redmi_note_poco', label: 'Xiaomi Redmi Note 13 / 12 / Poco', hfovDeg: 73.0, eqFocalMm: 24 },
  { id: 'vivo_v30_v29_y', label: 'Vivo V30 / V29 / Y-Series', hfovDeg: 71.0, eqFocalMm: 25 },
  { id: 'realme_oppo', label: 'Realme / Oppo Series', hfovDeg: 71.0, eqFocalMm: 25 },
  { id: 'action_cam_linear', label: 'GoPro / Action Cam (Linear)', hfovDeg: 86.0, eqFocalMm: 19 },
];

export const MOUNT_POSITION_PRESETS = [
  { id: 'two_wheeler_handlebar', label: 'Two-Wheeler Handlebar', mountHeightM: 1.15, pitchDeg: 6.5 },
  { id: 'car_dashboard', label: 'Car / Auto Dashboard', mountHeightM: 1.25, pitchDeg: 5.5 },
  { id: 'helmet_chest', label: 'Helmet / Chest Mount', mountHeightM: 1.45, pitchDeg: 7.5 },
  { id: 'handheld_walking', label: 'Handheld Walking', mountHeightM: 1.40, pitchDeg: 10.0 },
];

export function estimateFocalPxFor720p(hfovDeg) {
  const rad = (hfovDeg * Math.PI) / 360.0;
  return Math.round(640 / Math.tan(rad));
}
