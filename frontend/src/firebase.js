import { initializeApp } from 'firebase/app';
import { getAuth } from 'firebase/auth';
import { getFirestore } from 'firebase/firestore';
// import { getStorage } from 'firebase/storage'; // unused — Storage not implemented

const firebaseConfig = {
  apiKey: import.meta.env.VITE_FIREBASE_API_KEY,
  authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN,
  projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID,
  storageBucket: import.meta.env.VITE_FIREBASE_STORAGE_BUCKET,
  messagingSenderId: import.meta.env.VITE_FIREBASE_MESSAGING_SENDER_ID,
  appId: import.meta.env.VITE_FIREBASE_APP_ID,
  measurementId: import.meta.env.VITE_FIREBASE_MEASUREMENT_ID
};

const app = initializeApp(firebaseConfig);

export const auth = getAuth(app);
export const db = getFirestore(app);
// export const storage = getStorage(app); // unused — Storage not implemented

// TEMPORARY DEV AUTH BYPASS: disable via VITE_BYPASS_AUTH=false in frontend/.env
export const isAuthBypassed = import.meta.env.DEV && import.meta.env.VITE_BYPASS_AUTH === 'true';

export const DEV_BYPASS_USER = {
  uid: 'dev-bypass-user',
  email: 'dev@levelup.local',
  displayName: 'Dev User',
  getIdToken: async () => 'dev-bypass-token',
};

export const getEffectiveUser = () => auth.currentUser || (isAuthBypassed ? DEV_BYPASS_USER : null);

export const getEffectiveIdToken = async (forceRefresh = false) => {
  if (auth.currentUser) {
    return auth.currentUser.getIdToken(forceRefresh);
  }
  return isAuthBypassed ? 'dev-bypass-token' : null;
};

export default app;
